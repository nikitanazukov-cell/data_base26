SET search_path TO neva, public;

--E11
INSERT INTO role_e11 (role_code, role_name) VALUES
	(1, 'Product specialist'),
	(2, 'Sales manager'),
	(3, 'Accountant'),
	(4, 'Director');

--E1
INSERT INTO bank_e1 (bank_id, bank_name, address, country, licence_number) VALUES
	(1, 'North Bank', '10 Main Street, Moscow', 'Russia', 110001),
	(2, 'City Bank', '25 Central Avenue, Moscow', 'Russia', 110002);

--E4
INSERT INTO currency_e4 (currency_id, currency_name, country, description, currency_code) VALUES
	(1, 'Russian ruble', 'Russia', 'Russian ruble', 'RUB'),
	(2, 'US dollar', 'United States', 'United States dollar', 'USD'),
	(3, 'Euro', 'Eurozone', 'Euro', 'EUR');

--E10
INSERT INTO employee_e10
	(employee_id, role_code, full_name, inn, passport_no, passport_ser, birth_date, login, password)
VALUES
	(1, 1, 'Ivan Ivanov', 1000000001, 123456, 4501, DATE '1985-03-12', 'ivanov', 'demo_hash_ivanov'),
	(2, 2, 'Anna Petrova', 1000000002, 234567, 4502, DATE '1990-07-24', 'petrova', 'demo_hash_petrova'),
	(3, 3, 'Pavel Sidorov', 1000000003, 345678, 4503, DATE '1982-11-05', 'sidorov', 'demo_hash_sidorov'),
	(4, 4, 'Elena Smirnova', 1000000004, 456789, 4504, DATE '1978-01-19', 'smirnova', 'demo_hash_smirnova');

--E2
INSERT INTO buyer_e2
	(buyer_id, parent_buyer_id, buyer_name, country, legal_address, licence_number, buyer_category)
VALUES
	(1, NULL, 'Vector LLC', 'Russia', '15 Green Street, Moscow', 220001, 'Wholesale'),
	(2, 1, 'Vector Service LLC', 'Russia', '18 Green Street, Moscow', 220002, 'Service company'),
	(3, NULL, 'Techno JSC', 'Russia', '7 Industrial Road, Kazan', 220003, 'Enterprise');

--E3
INSERT INTO bank_account_e3
	(account_no, bank_id, buyer_id, currency_id, registered_by, account_category)
VALUES
	('40702810000000000001', 1, 1, 1, 3, 'Settlement'),
	('40702810000000000002', 2, 2, 2, 3, 'Settlement'),
	('40702810000000000003', 2, 3, 3, 3, 'Settlement'),
	('40702810000000000099', 1, NULL, 1, 3, 'Neva company settlement account'),
	('40702810000000000098', 1, NULL, 2, 3, 'Neva company settlement account'),
	('40702810000000000097', 2, NULL, 3, 3, 'Neva company settlement account');

--E12
INSERT INTO contact_person_e12 (contact_id, buyer_id, full_name, phone_number, email) VALUES
	(1, 1, 'Sergey Volkov', '+79990000001', 'volkov@example.test'),
	(2, 2, 'Maria Orlova', '+79990000002', 'orlova@example.test'),
	(3, 3, 'Alexey Morozov', '+79990000003', 'morozov@example.test');

--E5
INSERT INTO exchange_rate_e5
	(rate_id, base_currency_id, quote_currency_id, registered_by, rate_date, rate_value)
VALUES
	(1, 2, 1, 3, DATE '2026-11-06', 90.400000),
	(2, 3, 1, 3, DATE '2026-11-06', 98.100000),
	(3, 2, 1, 3, DATE '2026-11-07', 90.500000),
	(4, 3, 1, 3, DATE '2026-11-07', 98.200000),
	(5, 2, 1, 3, DATE '2026-11-08', 90.600000),
	(6, 3, 1, 3, DATE '2026-11-08', 98.400000),
	(7, 2, 1, 3, DATE '2026-11-09', 90.700000),
	(8, 3, 1, 3, DATE '2026-11-09', 98.500000);

--E7
INSERT INTO product_e7 (product_id, currency_id, registered_by, product_name, current_price) VALUES
	(1, 1, 1, 'Laptop A', 85000.00),
	(2, 1, 1, 'Wireless mouse', 1500.00),
	(3, 1, 1, 'Monitor 24', 25000.00),
	(4, 1, 1, 'Office printer', 19000.00),
	(5, 2, 1, 'Tablet B', 350.00);

--E8
INSERT INTO receipt_document_e8 (receipt_id, currency_id, employee_id, receipt_date) VALUES
	(1, 1, 1, DATE '2026-11-01'),
	(2, 1, 1, DATE '2026-11-03'),
	(3, 2, 1, DATE '2026-11-05');

--E13
INSERT INTO receipt_item_e13 (product_id, receipt_id, quantity, input_price) VALUES
	(1, 1, 10, 65000.00),
	(2, 1, 100, 800.00),
	(3, 1, 20, 18000.00),
	(2, 2, 50, 850.00),
	(4, 2, 10, 14000.00),
	(5, 3, 10, 200.00);

--E9
INSERT INTO sales_invoice_e9
	(invoice_id, registered_by, buyer_id, currency_id, invoice_date)
VALUES
	(1, 2, 1, 1, DATE '2026-11-06'),
	(2, 2, 2, 2, DATE '2026-11-08'),
	(3, 2, 3, 3, DATE '2026-11-09'),
	(4, 2, 1, 1, DATE '2026-11-12');

--E14
INSERT INTO invoice_item_e14 (product_id, invoice_id, currency_id, quantity, sale_price) VALUES
	(1, 1, 1, 1, 85000.00),
	(2, 1, 1, 10, 1500.00),
	(5, 2, 2, 2, 350.00),
	(4, 2, 2, 1, 200.00),
	(3, 3, 3, 2, 250.00),
	(2, 3, 3, 5, 17.00);

--E6
INSERT INTO payment_order_e6
	(payment_id, internal_number, payer_account_number, bank_number, payment_date,
	 recipient_account_number, amount, currency_id, accountant_id)
VALUES
	(1, 7001, '40702810000000000001', 9001, DATE '2026-11-07',
	 '40702810000000000099', 100000.00, 1, 3),
	(2, 7002, '40702810000000000003', 9002, DATE '2026-11-10',
	 '40702810000000000097', 585.00, 3, 3),
	(3, 7003, '40702810000000000002', 9003, DATE '2026-11-10',
	 '40702810000000000098', 300.00, 2, 3);

--E15
INSERT INTO payment_allocation_e15 (payment_id, invoice_id, allocated_amount) VALUES
	(1, 1, 100000.00),
	(2, 3, 585.00),
	(3, 2, 300.00);


SELECT setval(pg_get_serial_sequence('neva.bank_e1', 'bank_id'), COALESCE(MAX(bank_id), 1), true) FROM neva.bank_e1;
SELECT setval(pg_get_serial_sequence('neva.buyer_e2', 'buyer_id'), COALESCE(MAX(buyer_id), 1), true) FROM neva.buyer_e2;
SELECT setval(pg_get_serial_sequence('neva.currency_e4', 'currency_id'), COALESCE(MAX(currency_id), 1), true) FROM neva.currency_e4;
SELECT setval(pg_get_serial_sequence('neva.employee_e10', 'employee_id'), COALESCE(MAX(employee_id), 1), true) FROM neva.employee_e10;
SELECT setval(pg_get_serial_sequence('neva.exchange_rate_e5', 'rate_id'), COALESCE(MAX(rate_id), 1), true) FROM neva.exchange_rate_e5;
SELECT setval(pg_get_serial_sequence('neva.product_e7', 'product_id'), COALESCE(MAX(product_id), 1), true) FROM neva.product_e7;
SELECT setval(pg_get_serial_sequence('neva.receipt_document_e8', 'receipt_id'), COALESCE(MAX(receipt_id), 1), true) FROM neva.receipt_document_e8;
SELECT setval(pg_get_serial_sequence('neva.payment_order_e6', 'payment_id'), COALESCE(MAX(payment_id), 1), true) FROM neva.payment_order_e6;
SELECT setval(pg_get_serial_sequence('neva.sales_invoice_e9', 'invoice_id'), COALESCE(MAX(invoice_id), 1), true) FROM neva.sales_invoice_e9;
SELECT setval(pg_get_serial_sequence('neva.contact_person_e12', 'contact_id'), COALESCE(MAX(contact_id), 1), true) FROM neva.contact_person_e12;

SELECT 'bank_e1' AS table_name, COUNT(*) AS rows FROM neva.bank_e1
UNION ALL
SELECT 'buyer_e2', COUNT(*) FROM neva.buyer_e2
UNION ALL
SELECT 'bank_account_e3', COUNT(*) FROM neva.bank_account_e3
UNION ALL
SELECT 'currency_e4', COUNT(*) FROM neva.currency_e4
UNION ALL
SELECT 'exchange_rate_e5', COUNT(*) FROM neva.exchange_rate_e5
UNION ALL
SELECT 'payment_order_e6', COUNT(*) FROM neva.payment_order_e6
UNION ALL
SELECT 'product_e7', COUNT(*) FROM neva.product_e7
UNION ALL
SELECT 'receipt_document_e8', COUNT(*) FROM neva.receipt_document_e8
UNION ALL
SELECT 'sales_invoice_e9', COUNT(*) FROM neva.sales_invoice_e9
UNION ALL
SELECT 'employee_e10', COUNT(*) FROM neva.employee_e10
UNION ALL
SELECT 'role_e11', COUNT(*) FROM neva.role_e11
UNION ALL
SELECT 'contact_person_e12', COUNT(*) FROM neva.contact_person_e12
UNION ALL
SELECT 'receipt_item_e13', COUNT(*) FROM neva.receipt_item_e13
UNION ALL
SELECT 'invoice_item_e14', COUNT(*) FROM neva.invoice_item_e14
UNION ALL
SELECT 'payment_allocation_e15', COUNT(*) FROM neva.payment_allocation_e15;