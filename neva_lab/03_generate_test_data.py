#!/usr/bin/env python3
import argparse
import os
import random
import time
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

PRODUCT_TYPES = (
    "Laptop",
    "Monitor",
    "Printer",
    "Router",
    "Tablet",
    "Keyboard",
    "Mouse",
    "Scanner",
    "Server",
    "Projector",
)
BUYER_CATEGORIES = (
    "Retail store",
    "Wholesale",
    "Service company",
    "Manufacturer",
)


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


def create_company_accounts(cur, currency_ids: list[int], bank_ids: list[int], accountant_id: int,
                            used_account_numbers: set[str]) -> dict[int, str]:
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
            (account_no, random.choice(bank_ids), currency_id, accountant_id, "Company settlement account"),
        )
        company_accounts[currency_id] = account_no

    return company_accounts


def generate_exchange_rates(cur, currency_ids: list[int], accountant_id: int, count: int, today: date) -> int:
    if count <= 0 or len(currency_ids) < 2:
        return 0

    pairs = [(base, quote) for base in currency_ids for quote in currency_ids if base != quote]
    cur.execute("SELECT base_currency_id, quote_currency_id, rate_date FROM neva.exchange_rate_e5")
    used_keys = set(cur.fetchall())
    inserted = 0
    attempts = 0
    max_attempts = max(count * 30, 100)

    while inserted < count and attempts < max_attempts:
        attempts += 1
        base_currency_id, quote_currency_id = random.choice(pairs)
        rate_date = today - timedelta(days=random.randint(1, 730))
        key = (base_currency_id, quote_currency_id, rate_date)
        if key in used_keys:
            continue

        rate_value = Decimal(str(random.uniform(0.5, 150))).quantize(Decimal("0.000001"))
        cur.execute(
            """
            INSERT INTO neva.exchange_rate_e5
                (base_currency_id, quote_currency_id, registered_by, rate_date, rate_value)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (base_currency_id, quote_currency_id, rate_date) DO NOTHING
            """,
            (base_currency_id, quote_currency_id, accountant_id, rate_date, rate_value),
        )
        if cur.rowcount:
            used_keys.add(key)
            inserted += 1

    return inserted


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
            cur.execute("SELECT currency_id, currency_name FROM neva.currency_e4 ORDER BY currency_id")
            currencies = cur.fetchall()
            currency_ids = [row[0] for row in currencies]
            if not bank_ids or not currency_ids:
                raise RuntimeError("Banks or currencies are missing. Run 02_seed.sql first.")

            product_specialist_id = get_employee_id(cur, 1)
            manager_id = get_employee_id(cur, 2)
            accountant_id = get_employee_id(cur, 3)

            cur.execute("SELECT COALESCE(MAX(licence_number), 220000) FROM neva.buyer_e2")
            next_licence_number = cur.fetchone()[0] + 1
            cur.execute("SELECT COALESCE(MAX(internal_number), 7000) FROM neva.payment_order_e6")
            next_internal_number = cur.fetchone()[0] + 1
            cur.execute("SELECT COALESCE(MAX(bank_number), 9000) FROM neva.payment_order_e6")
            next_bank_number = cur.fetchone()[0] + 1
            cur.execute("SELECT account_no FROM neva.bank_account_e3")
            used_account_numbers = {row[0] for row in cur.fetchall()}

            company_accounts = create_company_accounts(
                cur, currency_ids, bank_ids, accountant_id, used_account_numbers
            )
            existing_buyer_ids = []
            cur.execute("SELECT buyer_id FROM neva.buyer_e2 ORDER BY buyer_id")
            existing_buyer_ids = [row[0] for row in cur.fetchall()]

            buyers = []
            buyer_accounts = {}
            for index in range(args.buyers):
                parent_buyer_id = None
                possible_parents = existing_buyer_ids + buyers
                if possible_parents and random.random() < 0.15:
                    parent_buyer_id = random.choice(possible_parents)

                licence_number = next_licence_number + index
                buyer_name = f"{licence_number} - {fake.company()}"[:100]
                address = fake.address().replace("\n", ", ")[:200]
                cur.execute(
                    """
                    INSERT INTO neva.buyer_e2
                        (parent_buyer_id, buyer_name, country, legal_address, licence_number, buyer_category)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING buyer_id
                    """,
                    (parent_buyer_id, buyer_name, "Russia", address, licence_number,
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
                         accountant_id, "Settlement"),
                    )
                    buyer_accounts[(buyer_id, currency_id)] = account_no

                for _ in range(random.randint(1, 3)):
                    full_name = fake.name()[:200]
                    phone_number = fake.numerify("+7##########")[:20]
                    email = fake.email()[:100]
                    cur.execute(
                        """
                        INSERT INTO neva.contact_person_e12 (buyer_id, full_name, phone_number, email)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (buyer_id, full_name, phone_number, email),
                    )

            currency_names = {currency_id: name for currency_id, name in currencies}
            for index in range(args.products):
                currency_id = currency_ids[index % len(currency_ids)]
                currency_name = currency_names[currency_id].lower()
                if "ruble" in currency_name or "руб" in currency_name:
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

            cur.execute("SELECT product_id, currency_id, current_price FROM neva.product_e7 ORDER BY product_id")
            all_products_by_currency = {currency_id: [] for currency_id in currency_ids}
            for product_id, currency_id, current_price in cur.fetchall():
                all_products_by_currency[currency_id].append((product_id, current_price))

            available_currency_ids = [
                currency_id for currency_id, products in all_products_by_currency.items() if products
            ]
            receipt_items_created = 0
            for _ in range(args.receipts):
                currency_id = random.choice(available_currency_ids)
                products = all_products_by_currency[currency_id]
                line_count = random.randint(1, min(12, len(products)))
                chosen_products = random.sample(products, line_count)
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

            invoice_items_created = 0
            paid_invoices_created = 0
            for _ in range(args.invoices):
                buyer_id = random.choice(buyers)
                currency_id = random.choice(available_currency_ids)
                products = all_products_by_currency[currency_id]
                line_count = random.randint(1, min(6, len(products)))
                chosen_products = random.sample(products, line_count)
                invoice_date = today - timedelta(days=random.randint(1, 730))
                invoice_lines = []
                invoice_total = Decimal("0.00")

                for product_id, current_price in chosen_products:
                    quantity = random.randint(1, 10)
                    sale_price = money(current_price * Decimal(str(random.uniform(1.05, 1.35))))
                    invoice_total += sale_price * quantity
                    invoice_lines.append((product_id, quantity, sale_price))

                is_paid = random.random() < PAID_INVOICE_SHARE
                payment_id = None
                internal_number = None
                payment_date = None

                if is_paid:
                    days_since_invoice = (today - invoice_date).days
                    payment_date = invoice_date + timedelta(days=random.randint(0, min(45, days_since_invoice)))
                    internal_number = next_internal_number
                    bank_number = next_bank_number
                    next_internal_number += 1
                    next_bank_number += 1
                    payer_account_number = buyer_accounts[(buyer_id, currency_id)]
                    recipient_account_number = company_accounts[currency_id]
                    cur.execute(
                        """
                        INSERT INTO neva.payment_order_e6
                            (internal_number, payer_account_number, bank_number, payment_date,
                             recipient_account_number, amount, currency_id, accountant_id)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING payment_id
                        """,
                        (internal_number, payer_account_number, bank_number, payment_date,
                         recipient_account_number, money(invoice_total), currency_id, accountant_id),
                    )
                    payment_id = cur.fetchone()[0]
                    paid_invoices_created += 1

                cur.execute(
                    """
                    INSERT INTO neva.sales_invoice_e9
                        (payment_id, registered_by, buyer_id, invoice_date, payment_date, internal_number)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING invoice_id
                    """,
                    (payment_id, manager_id, buyer_id, invoice_date, payment_date, internal_number),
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

            rates_created = generate_exchange_rates(cur, currency_ids, accountant_id, args.exchange_rates, today)

    elapsed = time.perf_counter() - started
    print("Test data generation completed.")
    print(f"Buyers: {args.buyers}")
    print(f"Bank accounts: {args.buyers * len(currency_ids)} buyer accounts plus company accounts")
    print(f"Contact persons: between {args.buyers} and {args.buyers * 3}")
    print(f"Products: {args.products}")
    print(f"Receipts: {args.receipts}; receipt positions: {receipt_items_created}")
    print(f"Invoices: {args.invoices}; invoice positions: {invoice_items_created}")
    print(f"Paid invoices and payment orders: {paid_invoices_created}")
    print(f"Exchange rates added: {rates_created}")
    print(f"Elapsed: {elapsed:.1f} seconds")
    print("A new batch is added on every run. Existing records are not deleted.")


if __name__ == "__main__":
    main()
