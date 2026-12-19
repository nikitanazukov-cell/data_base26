#!/usr/bin/env python3
import argparse
import os
import random
import time
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

import psycopg
from faker import Faker

DEFAULT_BUYER_COUNT = 100
DEFAULT_PRODUCT_COUNT = 300
DEFAULT_RECEIPT_COUNT = 100
DEFAULT_INVOICE_COUNT = 1000
DEFAULT_EXCHANGE_RATE_COUNT = 60
PAID_INVOICE_SHARE = 0.70
PARTIAL_PAYMENT_SHARE = 0.35
CROSS_CURRENCY_PAYMENT_SHARE = 0.25

PRODUCT_TYPES = ("Ноутбук", "Монитор", "Принтер", "Маршрутизатор", "Планшет", "Клавиатура", "Мышь", "Сканер", "Сервер", "Проектор",)
BUYER_CATEGORIES = ("Розничный магазин", "Оптовик", "Сервисная компания", "Производитель",)


def money(value: Decimal) -> Decimal:
	return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def make_account_number(used_numbers: set[str]) -> str:
	while True:
		account_number = f"40702810{random.randint(0, 999999999999):012d}"
		if account_number not in used_numbers:
			used_numbers.add(account_number)
			return account_number


def get_employee_id(cur, role_code: int) -> int:
	cur.execute(
		"SELECT employee_id FROM neva.employee_e10 WHERE role_code = %s ORDER BY employee_id LIMIT 1",
		(role_code,),
	)
	row = cur.fetchone()
	if row is None:
		raise RuntimeError(f"No employee found for role_code={role_code}. Run 02_seed.sql first.")
	return row[0]


def lookup_rate_to_rub(cur, currency_id: int, rate_date: date, rub_id: int) -> Decimal:
	if currency_id == rub_id:
		return Decimal("1")

	cur.execute(
		"""
		SELECT rate_value
		FROM neva.exchange_rate_e5
		WHERE base_currency_id = %s
		  AND quote_currency_id = %s
		  AND rate_date <= %s
		ORDER BY rate_date DESC, rate_id DESC
		LIMIT 1
		""",
		(currency_id, rub_id, rate_date),
	)
	row = cur.fetchone()
	if row is not None:
		return Decimal(row[0])

	cur.execute(
		"""
		SELECT rate_value
		FROM neva.exchange_rate_e5
		WHERE base_currency_id = %s
		  AND quote_currency_id = %s
		  AND rate_date <= %s
		ORDER BY rate_date DESC, rate_id DESC
		LIMIT 1
		""",
		(rub_id, currency_id, rate_date),
	)
	row = cur.fetchone()
	if row is not None:
		return Decimal("1") / Decimal(row[0])

	raise RuntimeError(
		f"No exchange rate to RUB for currency_id={currency_id} on {rate_date}. "
		"Add an exchange rate to RUB or a reverse rate from RUB."
	)


def create_company_accounts(
	cur,
	currency_ids: list[int],
	bank_ids: list[int],
	accountant_id: int,
	used_account_numbers: set[str],
) -> dict[int, str]:
	cur.execute(
		"SELECT currency_id, account_no FROM neva.bank_account_e3 WHERE buyer_id IS NULL ORDER BY account_no"
	)
	company_accounts = {}
	for currency_id, account_no in cur.fetchall():
		company_accounts.setdefault(currency_id, account_no)

	for currency_id in currency_ids:
		if currency_id in company_accounts:
			continue
		account_no = make_account_number(used_account_numbers)
		cur.execute(
			"""
			INSERT INTO neva.bank_account_e3
				(account_no, bank_id, buyer_id, currency_id, registered_by, account_category)
			VALUES (%s, %s, NULL, %s, %s, %s)
			""",
			(account_no, random.choice(bank_ids), currency_id, accountant_id, "Счёт предприятия"),
		)
		company_accounts[currency_id] = account_no

	return company_accounts


def generate_exchange_rates(
	cur,
	currencies: list[tuple[int, str, str]],
	rub_id: int,
	accountant_id: int,
	count: int,
	today: date,
) -> int:
	non_rub_currencies = [item for item in currencies if item[0] != rub_id]
	if count <= 0 or not non_rub_currencies:
		return 0

	inserted = 0
	base_count, remainder = divmod(count, len(non_rub_currencies))

	for index, (currency_id, currency_name, currency_code) in enumerate(non_rub_currencies):
		currency_count = base_count + (1 if index < remainder else 0)
		if currency_count == 0:
			continue

		for rate_index in range(currency_count):
			if currency_count == 1:
				days_ago = 0
			else:
				days_ago = round(730 * (currency_count - 1 - rate_index) / (currency_count - 1))
			rate_date = today - timedelta(days=days_ago)

			if currency_code == "USD":
				rate_value = Decimal(str(random.uniform(85, 105)))
			elif currency_code == "EUR":
				rate_value = Decimal(str(random.uniform(90, 120)))
			else:
				rate_value = Decimal(str(random.uniform(1, 200)))
			rate_value = rate_value.quantize(Decimal("0.000001"))

			cur.execute(
				"""
				INSERT INTO neva.exchange_rate_e5
					(base_currency_id, quote_currency_id, registered_by, rate_date, rate_value)
				VALUES (%s, %s, %s, %s, %s)
				ON CONFLICT (base_currency_id, quote_currency_id, rate_date) DO NOTHING
				""",
				(currency_id, rub_id, accountant_id, rate_date, rate_value),
			)
			inserted += cur.rowcount

	return inserted


def create_payment_orders_and_allocations(
	cur,
	invoices: list[dict],
	currency_ids: list[int],
	rub_id: int,
	buyer_accounts: dict[tuple[int, int], str],
	company_accounts: dict[int, str],
	accountant_id: int,
) -> tuple[int, int, int, int]:
	cur.execute("SELECT COALESCE(MAX(internal_number), 7000) FROM neva.payment_order_e6")
	next_internal_number = cur.fetchone()[0] + 1
	cur.execute("SELECT COALESCE(MAX(bank_number), 9000) FROM neva.payment_order_e6")
	next_bank_number = cur.fetchone()[0] + 1

	grouped_events = defaultdict(list)
	paid_invoice_ids = set()
	partial_invoice_ids = set()

	for invoice in invoices:
		if random.random() >= PAID_INVOICE_SHARE:
			continue

		paid_invoice_ids.add(invoice["invoice_id"])
		if random.random() < PARTIAL_PAYMENT_SHARE:
			fractions = [Decimal(str(random.uniform(0.25, 0.75)))]
			partial_invoice_ids.add(invoice["invoice_id"])
		elif random.random() < 0.25:
			first_fraction = Decimal(str(random.uniform(0.30, 0.70)))
			fractions = [first_fraction, Decimal("1") - first_fraction]
		else:
			fractions = [Decimal("1")]

		if random.random() < CROSS_CURRENCY_PAYMENT_SHARE:
			payment_currency_id = random.choice(currency_ids)
		else:
			payment_currency_id = invoice["currency_id"]

		for installment_no, fraction in enumerate(fractions, start=1):
			grouped_events[(invoice["buyer_id"], payment_currency_id, installment_no)].append(
				{
					"invoice_id": invoice["invoice_id"],
					"invoice_currency_id": invoice["currency_id"],
					"invoice_date": invoice["invoice_date"],
					"invoice_amount": money(invoice["total"] * fraction),
				}
			)

	payment_count = 0
	allocation_count = 0
	previous_group_dates = {}

	for group_key in sorted(grouped_events):
		buyer_id, payment_currency_id, installment_no = group_key
		events = grouped_events[group_key]
		latest_invoice_date = max(event["invoice_date"] for event in events)
		payment_date = min(date.today(), latest_invoice_date + timedelta(days=random.randint(0, 30)))

		previous_key = (buyer_id, payment_currency_id)
		if installment_no > 1 and previous_key in previous_group_dates:
			payment_date = max(payment_date, min(date.today(), previous_group_dates[previous_key] + timedelta(days=1)))
		previous_group_dates[previous_key] = payment_date

		payment_rate = lookup_rate_to_rub(cur, payment_currency_id, payment_date, rub_id)
		allocation_rows = []
		payment_total = Decimal("0.00")

		for event in events:
			invoice_rate = lookup_rate_to_rub(cur, event["invoice_currency_id"], payment_date, rub_id)
			allocated_amount = money(event["invoice_amount"] * invoice_rate / payment_rate)
			if allocated_amount <= 0:
				continue
			allocation_rows.append((event["invoice_id"], allocated_amount))
			payment_total += allocated_amount

		if not allocation_rows or payment_total <= 0:
			continue

		payment_amount = money(payment_total)
		allocated_total = money(sum((amount for _, amount in allocation_rows), Decimal("0.00")))
		if allocated_total > payment_amount:
			raise ValueError(
				f"Allocations ({allocated_total}) exceed payment amount ({payment_amount})."
			)

		payer_account_number = buyer_accounts[(buyer_id, payment_currency_id)]
		recipient_account_number = company_accounts[payment_currency_id]
		cur.execute(
			"""
			INSERT INTO neva.payment_order_e6
				(internal_number, payer_account_number, bank_number, payment_date,
				 recipient_account_number, amount, currency_id, accountant_id)
			VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
			RETURNING payment_id
			""",
			(next_internal_number, payer_account_number, next_bank_number, payment_date,
			 recipient_account_number, payment_amount, payment_currency_id, accountant_id),
		)
		payment_id = cur.fetchone()[0]
		next_internal_number += 1
		next_bank_number += 1
		payment_count += 1

		for invoice_id, allocated_amount in allocation_rows:
			cur.execute(
				"""
				INSERT INTO neva.payment_allocation_e15 (payment_id, invoice_id, allocated_amount)
				VALUES (%s, %s, %s)
				""",
				(payment_id, invoice_id, allocated_amount),
			)
			allocation_count += 1

	fully_or_partially_paid = len(paid_invoice_ids)
	return payment_count, allocation_count, fully_or_partially_paid, len(partial_invoice_ids)


def parse_args():
	parser = argparse.ArgumentParser(description="Generate related test data for the Neva database.")
	parser.add_argument("--buyers", type=int, default=DEFAULT_BUYER_COUNT)
	parser.add_argument("--products", type=int, default=DEFAULT_PRODUCT_COUNT)
	parser.add_argument("--receipts", type=int, default=DEFAULT_RECEIPT_COUNT)
	parser.add_argument("--invoices", type=int, default=DEFAULT_INVOICE_COUNT)
	parser.add_argument("--exchange-rates", type=int, default=DEFAULT_EXCHANGE_RATE_COUNT)
	parser.add_argument("--seed", type=int, default=None, help="Optional seed for repeatable test data.")
	return parser.parse_args()


def main() -> None:
	args = parse_args()
	counts = (args.buyers, args.products, args.receipts, args.invoices, args.exchange_rates)
	if any(value < 0 for value in counts):
		raise SystemExit("All generation counts must be zero or greater.")
	if args.invoices and (not args.buyers or not args.products):
		raise SystemExit("Invoices require at least one generated buyer and one generated product.")
	if args.receipts and not args.products:
		raise SystemExit("Receipts require at least one generated product.")
	if args.invoices and not args.receipts:
		raise SystemExit("Sales of newly generated products require receipts.")

	if args.seed is not None:
		random.seed(args.seed)

	fake = Faker("ru_RU")
	if args.seed is not None:
		fake.seed_instance(args.seed)

	dsn = os.getenv("DATABASE_URL", "dbname=neva")
	started = time.perf_counter()
	today = date.today()

	with psycopg.connect(dsn) as conn:
		with conn.cursor() as cur:
			cur.execute("SELECT bank_id FROM neva.bank_e1 ORDER BY bank_id")
			bank_ids = [row[0] for row in cur.fetchall()]
			cur.execute("SELECT currency_id, currency_name, currency_code FROM neva.currency_e4 ORDER BY currency_id")
			currencies = cur.fetchall()
			currency_ids = [row[0] for row in currencies]
			currency_codes = {currency_id: code for currency_id, _, code in currencies}
			rub_id = next((currency_id for currency_id, _, code in currencies if code == "RUB"), None)
			if not bank_ids or not currency_ids or rub_id is None:
				raise RuntimeError("Banks, currencies or RUB are missing. Run 02_seed.sql first.")

			product_specialist_id = get_employee_id(cur, 1)
			manager_id = get_employee_id(cur, 2)
			accountant_id = get_employee_id(cur, 3)

			cur.execute("SELECT COALESCE(MAX(licence_number), 220000) FROM neva.buyer_e2")
			next_licence_number = cur.fetchone()[0] + 1
			cur.execute("SELECT account_no FROM neva.bank_account_e3")
			used_account_numbers = {row[0] for row in cur.fetchall()}

			company_accounts = create_company_accounts(
				cur, currency_ids, bank_ids, accountant_id, used_account_numbers
			)
			rates_created = generate_exchange_rates(
				cur, currencies, rub_id, accountant_id, args.exchange_rates, today
			)

			cur.execute("SELECT buyer_id FROM neva.buyer_e2 ORDER BY buyer_id")
			existing_buyer_ids = [row[0] for row in cur.fetchall()]

			buyers = []
			buyer_accounts = {}
			for index in range(args.buyers):
				possible_parents = existing_buyer_ids + buyers
				parent_buyer_id = random.choice(possible_parents) if possible_parents and random.random() < 0.15 else None
				licence_number = next_licence_number + index
				buyer_name = f"{fake.company()} #{licence_number}"[:100]
				address = fake.address().replace("\n", ", ")[:200]
				cur.execute(
					"""
					INSERT INTO neva.buyer_e2
						(parent_buyer_id, buyer_name, country, legal_address, licence_number, buyer_category)
					VALUES (%s, %s, %s, %s, %s, %s)
					RETURNING buyer_id
					""",
					(parent_buyer_id, buyer_name, "Россия", address, licence_number,
					 random.choice(BUYER_CATEGORIES)),
				)
				buyer_id = cur.fetchone()[0]
				buyers.append(buyer_id)

				for currency_id in currency_ids:
					account_no = make_account_number(used_account_numbers)
					cur.execute(
						"""
						INSERT INTO neva.bank_account_e3
							(account_no, bank_id, buyer_id, currency_id, registered_by, account_category)
						VALUES (%s, %s, %s, %s, %s, %s)
						""",
						(account_no, random.choice(bank_ids), buyer_id, currency_id,
						 accountant_id, "Расчётный"),
					)
					buyer_accounts[(buyer_id, currency_id)] = account_no

				for _ in range(random.randint(1, 3)):
					cur.execute(
						"""
						INSERT INTO neva.contact_person_e12 (buyer_id, full_name, phone_number, email)
						VALUES (%s, %s, %s, %s)
						""",
						(buyer_id, fake.name()[:200], fake.numerify("+7##########")[:20], fake.email()[:100]),
					)

			products_by_currency = {currency_id: [] for currency_id in currency_ids}
			for index in range(args.products):
				currency_id = currency_ids[index % len(currency_ids)]
				currency_code = currency_codes[currency_id]
				if currency_code == "RUB":
					low_price, high_price = 500, 250000
				else:
					low_price, high_price = 10, 5000
				current_price = money(Decimal(random.randint(low_price, high_price)))
				product_name = f"{random.choice(PRODUCT_TYPES)} {fake.word().title()} {index + 1:05d}"[:200]
				cur.execute(
					"""
					INSERT INTO neva.product_e7 (currency_id, registered_by, product_name, current_price)
					VALUES (%s, %s, %s, %s)
					RETURNING product_id
					""",
					(currency_id, product_specialist_id, product_name, current_price),
				)
				product_id = cur.fetchone()[0]
				products_by_currency[currency_id].append((product_id, current_price))

			receipt_items_created = 0
			deliveries = []
			for _ in range(args.receipts):
				currency_id = random.choice([key for key, value in products_by_currency.items() if value])
				products = products_by_currency[currency_id]
				chosen_products = random.sample(products, random.randint(1, min(12, len(products))))
				receipt_date = today - timedelta(days=random.randint(1, 730))
				cur.execute(
					"""
					INSERT INTO neva.receipt_document_e8 (currency_id, employee_id, receipt_date)
					VALUES (%s, %s, %s)
					RETURNING receipt_id
					""",
					(currency_id, product_specialist_id, receipt_date),
				)
				receipt_id = cur.fetchone()[0]
				for product_id, current_price in chosen_products:
					quantity = random.randint(1, 500)
					input_price = money(current_price * Decimal(str(random.uniform(0.65, 0.90))))
					cur.execute(
						"""
						INSERT INTO neva.receipt_item_e13 (product_id, receipt_id, quantity, input_price)
						VALUES (%s, %s, %s, %s)
						""",
						(product_id, receipt_id, quantity, input_price),
					)
					receipt_items_created += 1
					deliveries.append((receipt_date, currency_id, product_id, current_price, quantity))

			invoice_items_created = 0
			invoices = []
			remaining_units = sum(row[-1] for row in deliveries)
			if remaining_units < args.invoices:
				raise ValueError("Insufficient units for requested invoices. Increase --receipts.")
			deliveries.sort(reverse=True)
			available = defaultdict(dict)
			sale_dates = sorted(today - timedelta(days=random.randint(1, 730))
								for _ in range(args.invoices))
			invoice_date = today - timedelta(days=730)
			for index, planned_date in enumerate(sale_dates):
				invoice_date = max(invoice_date, planned_date)
				if not available:
					invoice_date = max(invoice_date, deliveries[-1][0])
				while deliveries and deliveries[-1][0] <= invoice_date:
					_, currency_id, product_id, price, units = deliveries.pop()
					items = available[currency_id]
					prior_units = items.get(product_id, (price, 0))[1]
					items[product_id] = (price, prior_units + units)

				buyer_id = random.choice(buyers)
				currency_id = random.choice(list(available))
				items = available[currency_id]
				budget = remaining_units - (args.invoices - index - 1)
				line_count = random.randint(1, min(6, len(items), budget))
				chosen_products = random.sample(list(items), line_count)
				invoice_lines = []
				invoice_total = Decimal("0.00")

				for line_no, product_id in enumerate(chosen_products):
					current_price, on_hand = items[product_id]
					other_lines = line_count - line_no - 1
					quantity = random.randint(1, min(10, on_hand, budget - other_lines))
					budget -= quantity
					remaining_units -= quantity
					if quantity == on_hand:
						del items[product_id]
					else:
						items[product_id] = (current_price, on_hand - quantity)
					sale_price = money(current_price * Decimal(str(random.uniform(1.05, 1.35))))
					invoice_total += sale_price * quantity
					invoice_lines.append((product_id, quantity, sale_price))
				if not items:
					del available[currency_id]

				cur.execute(
					"""
					INSERT INTO neva.sales_invoice_e9
						(registered_by, buyer_id, currency_id, invoice_date)
					VALUES (%s, %s, %s, %s)
					RETURNING invoice_id
					""",
					(manager_id, buyer_id, currency_id, invoice_date),
				)
				invoice_id = cur.fetchone()[0]

				for product_id, quantity, sale_price in invoice_lines:
					cur.execute(
						"""
						INSERT INTO neva.invoice_item_e14
							(product_id, invoice_id, currency_id, quantity, sale_price)
						VALUES (%s, %s, %s, %s, %s)
						""",
						(product_id, invoice_id, currency_id, quantity, sale_price),
					)
					invoice_items_created += 1

				invoices.append(
					{
						"invoice_id": invoice_id,
						"buyer_id": buyer_id,
						"currency_id": currency_id,
						"invoice_date": invoice_date,
						"total": money(invoice_total),
					}
				)

			payments_created, allocations_created, paid_invoices, partial_invoices = (
				create_payment_orders_and_allocations(
					cur, invoices, currency_ids, rub_id, buyer_accounts,
					company_accounts, accountant_id,
				)
			)

	elapsed = time.perf_counter() - started
	print("Test data generation completed.")
	print(f"Buyers: {args.buyers}")
	print(f"Bank accounts: {args.buyers * len(currency_ids)} buyer accounts plus company accounts")
	print(f"Contact persons: between {args.buyers} and {args.buyers * 3}")
	print(f"Products: {args.products}")
	print(f"Receipts: {args.receipts}; receipt positions: {receipt_items_created}")
	print(f"Invoices: {args.invoices}; invoice positions: {invoice_items_created}")
	print(f"Invoices with payments: {paid_invoices}; partially paid invoices: {partial_invoices}")
	print(f"Payment orders: {payments_created}; payment allocations: {allocations_created}")
	print(f"Exchange rates added: {rates_created}")
	print(f"Elapsed: {elapsed:.1f} seconds")
	print("A new batch is added on every run. Existing records are not deleted.")


if __name__ == "__main__":
	main()
