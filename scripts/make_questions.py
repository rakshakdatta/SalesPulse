"""Writes eval/questions.csv. Each question states exactly what to return so it has one right answer."""
import csv
from pathlib import Path

D, L = "reporting.daily_sales", "reporting.sales_lines"
Y11 = "BETWEEN '2011-01-01' AND '2011-12-31'"
Y10 = "BETWEEN '2010-01-01' AND '2010-12-31'"
UK = "'United Kingdom'"

Q = [
    ("What was the total net revenue in 2011?", f"SELECT round(sum(revenue),2) FROM {D} WHERE day {Y11}"),
    ("What was the total net revenue in 2010?", f"SELECT round(sum(revenue),2) FROM {D} WHERE day {Y10}"),
    ("What was the net revenue in March 2011?", f"SELECT round(sum(revenue),2) FROM {D} WHERE day BETWEEN '2011-03-01' AND '2011-03-31'"),
    ("How many orders were placed in November 2011?", f"SELECT sum(orders) FROM {D} WHERE day BETWEEN '2011-11-01' AND '2011-11-30'"),
    ("How many units were sold, net of returns, in 2011?", f"SELECT sum(units) FROM {D} WHERE day {Y11}"),
    ("Which single day had the highest net revenue? Return the date.", f"SELECT day FROM {D} ORDER BY revenue DESC LIMIT 1"),
    ("Which single day had the most orders? Return the date.", f"SELECT day FROM {D} ORDER BY orders DESC, day LIMIT 1"),
    ("What was the net revenue on 1 December 2010?", f"SELECT revenue FROM {D} WHERE day='2010-12-01'"),
    ("How many days in 2011 had no orders at all?", f"SELECT count(*) FROM {D} WHERE day {Y11} AND orders=0"),
    ("What was the average daily net revenue across trading days (days with at least one order) in 2011?", f"SELECT round(avg(revenue),2) FROM {D} WHERE day {Y11} AND orders>0"),
    ("Which month of 2011 had the highest net revenue? Return the month number.", f"SELECT extract(month FROM day) FROM {D} WHERE day {Y11} GROUP BY 1 ORDER BY sum(revenue) DESC LIMIT 1"),
    ("Show net revenue for each month of 2011, as month number and revenue, in month order.", f"SELECT extract(month FROM day) AS m, round(sum(revenue),2) FROM {D} WHERE day {Y11} GROUP BY 1 ORDER BY 1"),
    ("How many distinct countries are in the sales data?", f"SELECT count(DISTINCT country) FROM {L}"),
    ("What are the top 5 countries by net revenue? Return country names, highest first.", f"SELECT country FROM {L} GROUP BY country ORDER BY sum(revenue) DESC LIMIT 5"),
    ("What are the top 5 countries outside the United Kingdom by net revenue in 2011? Highest first.", f"SELECT country FROM {L} WHERE country<>{UK} AND sale_date {Y11} GROUP BY country ORDER BY sum(revenue) DESC LIMIT 5"),
    ("What was the total net revenue from Germany?", f"SELECT round(sum(revenue),2) FROM {L} WHERE country='Germany'"),
    ("What was the total net revenue from France in 2011?", f"SELECT round(sum(revenue),2) FROM {L} WHERE country='France' AND sale_date {Y11}"),
    ("How many orders came from EIRE?", f"SELECT count(DISTINCT invoice) FROM {L} WHERE country='EIRE' AND NOT is_cancellation"),
    ("What percentage of total net revenue came from the United Kingdom?", f"SELECT round(100*sum(revenue) FILTER (WHERE country={UK})/sum(revenue),2) FROM {L}"),
    ("Which country had the most orders outside the United Kingdom? Return the name.", f"SELECT country FROM {L} WHERE country<>{UK} AND NOT is_cancellation GROUP BY country ORDER BY count(DISTINCT invoice) DESC LIMIT 1"),
    ("What are the 5 products with the most units sold, excluding cancellations? Return the product descriptions, highest first.", f"SELECT description FROM {L} WHERE NOT is_cancellation GROUP BY description ORDER BY sum(quantity) DESC LIMIT 5"),
    ("What are the 5 products with the highest net revenue in 2011? Return the descriptions, highest first.", f"SELECT description FROM {L} WHERE sale_date {Y11} GROUP BY description ORDER BY sum(revenue) DESC LIMIT 5"),
    ("How many distinct stock codes have been sold?", f"SELECT count(DISTINCT stock_code) FROM {L} WHERE NOT is_cancellation"),
    ("How many units of WHITE HANGING HEART T-LIGHT HOLDER were sold, excluding cancellations?", f"SELECT sum(quantity) FROM {L} WHERE description ILIKE 'WHITE HANGING HEART T-LIGHT HOLDER' AND NOT is_cancellation"),
    ("What was the net revenue from REGENCY CAKESTAND 3 TIER?", f"SELECT round(sum(revenue),2) FROM {L} WHERE description ILIKE 'REGENCY CAKESTAND 3 TIER'"),
    ("How many cancellation invoices were there in 2011?", f"SELECT count(DISTINCT invoice) FROM {L} WHERE is_cancellation AND sale_date {Y11}"),
    ("What was the total value of cancellations in 2011, as a positive number?", f"SELECT round(-sum(revenue),2) FROM {L} WHERE is_cancellation AND sale_date {Y11}"),
    ("What was the average order value in 2011 (gross revenue divided by orders)?", f"SELECT round(sum(gross_revenue)/sum(orders),2) FROM {D} WHERE day {Y11}"),
    ("Which weekday has the highest total net revenue? Return the weekday as a number where Sunday is 0.", f"SELECT extract(dow FROM day) FROM {D} GROUP BY 1 ORDER BY sum(revenue) DESC LIMIT 1"),
    ("How many invoice lines are in the data, including cancellations?", f"SELECT count(*) FROM {L}"),
    ("What was the largest single order by value? Return the invoice number.", f"SELECT invoice FROM {L} WHERE NOT is_cancellation GROUP BY invoice ORDER BY sum(revenue) DESC LIMIT 1"),
    ("How many days have been flagged as unusual?", "SELECT count(*) FROM reporting.anomalies WHERE is_anomaly"),
    ("How many unusual days were spikes?", "SELECT count(*) FROM reporting.anomalies WHERE direction='spike'"),
    ("How many unusual days were drops?", "SELECT count(*) FROM reporting.anomalies WHERE direction='drop'"),
    ("List the 5 most recent unusual days, newest first. Return the dates.", "SELECT day FROM reporting.anomalies WHERE is_anomaly ORDER BY day DESC LIMIT 5"),
    ("What is the total revenue forecast by the lightgbm model in the newest forecast?", "SELECT round(sum(revenue),2) FROM reporting.forecasts WHERE model='lightgbm' AND made_on=(SELECT max(made_on) FROM reporting.forecasts)"),
    ("What was the net revenue in the last 7 days of the data?", f"SELECT round(sum(revenue),2) FROM {D} WHERE day > (SELECT max(day) FROM {D}) - 7"),
    ("By how much did net revenue change from October 2011 to November 2011?", f"SELECT round(sum(revenue) FILTER (WHERE day BETWEEN '2011-11-01' AND '2011-11-30') - sum(revenue) FILTER (WHERE day BETWEEN '2011-10-01' AND '2011-10-31'),2) FROM {D}"),
    ("Which 3 months (as year and month number) had the most orders? Highest first.", f"SELECT extract(year FROM day), extract(month FROM day) FROM {D} GROUP BY 1,2 ORDER BY sum(orders) DESC LIMIT 3"),
    ("What was the highest unit price charged for any product sold?", f"SELECT max(price) FROM {L} WHERE NOT is_cancellation"),
]

path = Path(__file__).resolve().parents[1] / "eval" / "questions.csv"
path.parent.mkdir(exist_ok=True)
with path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["id", "question", "gold_sql"])
    writer.writerows((i, q, s) for i, (q, s) in enumerate(Q, 1))
print(f"{len(Q)} questions written")
