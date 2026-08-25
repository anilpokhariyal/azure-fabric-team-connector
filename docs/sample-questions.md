# Sample Questions & Expected Answers

Validation guide for the **Sales Data Agent** against the current **`dbo.sales`** dataset in the Fabric Warehouse.

> An Eventhouse (ADX/KQL) copy of the same `sales` data also exists. See [adx-eventhouse.md](adx-eventhouse.md). **Teams / Function (SPN) still use the Warehouse** because Microsoft does not yet support SPN auth for Data Agents on KQL databases.

Use this document for:
- Teams chat demos
- UAT / smoke testing
- Client walkthroughs

> **Note:** The agent may phrase answers differently each time, but the **numbers and facts below should match**. Allow minor wording differences (e.g. “8,150” vs “The total sales for last month were 8,150.”).

---

## Current dataset

| Property | Value |
|----------|--------|
| **Table** | `dbo.sales` |
| **Rows** | 12 |
| **Total revenue** | **10,460** |
| **Average order amount** | **~871.67** |
| **Total units sold** | **70** |
| **Date range** | May 2026 – July 2026 |

### Columns

| Column | Description |
|--------|-------------|
| `order_id` | Unique order identifier |
| `order_date` | Date the order was placed |
| `customer_name` | Customer name |
| `product_name` | Product sold |
| `category` | Product category (Electronics, Furniture, Stationery) |
| `region` | Sales region (West, South, North, East) |
| `quantity` | Units sold |
| `unit_price` | Price per unit |
| `amount` | Total sale value (`quantity × unit_price`) |

---

## Quick smoke test

| # | Question | Expected answer |
|---|----------|-----------------|
| 1 | `Show me total sales last month` | **8,150** (June 2026 when run in July 2026) |

If this works, the full pipeline is healthy: **Teams → Function App → Fabric Agent → Warehouse**.

---

## Basic aggregation questions

| # | Question | Expected answer |
|---|----------|-----------------|
| 2 | `How many rows are in the sales table?` | **12 rows** |
| 3 | `What is the total sales amount?` | **10,460** |
| 4 | `What is the average sale amount?` | **~871.67** |
| 5 | `How many units were sold in total?` | **70 units** |

---

## Time-based questions

| # | Question | Expected answer |
|---|----------|-----------------|
| 6 | `Show total sales by month` | May 2026: **1,260** · June 2026: **8,150** · July 2026: **1,050** |
| 7 | `Show me total sales last month` | **8,150** |
| 8 | `What were sales this month?` | **1,050** (July 2026 when run in July 2026) |

---

## Region questions

| # | Question | Expected answer |
|---|----------|-----------------|
| 9 | `Show total sales by region` | West **3,880** · South **2,400** · North **2,550** · East **1,630** |
| 10 | `What were total sales in the West region?` | **3,880** |
| 11 | `Which region had the highest sales?` | **West** (3,880) |

---

## Category & product questions

| # | Question | Expected answer |
|---|----------|-----------------|
| 12 | `Show total sales by category` | Electronics **6,880** · Furniture **3,330** · Stationery **250** |
| 13 | `Show me sales for Electronics category` | **6,880** |
| 14 | `Which product had the highest sales?` | **Laptop Pro 14** |
| 15 | `What is the highest single order amount?` | **2,400** |

---

## Customer questions

| # | Question | Expected answer |
|---|----------|-----------------|
| 16 | `How many orders did Acme Corp place?` | **2 orders** |
| 17 | `Who are the customers in the sales data?` | List of customer names from the table (e.g. Acme Corp and others) |

---

## Schema & metadata questions

| # | Question | Expected answer |
|---|----------|-----------------|
| 18 | `What columns are in the sales table?` | `order_id`, `order_date`, `customer_name`, `product_name`, `category`, `region`, `quantity`, `unit_price`, `amount` |
| 19 | `What tables can you see?` | Should reference **`sales`** / **`dbo.sales`** |

---

## Recommended demo flow (5 questions)

Use this sequence for a client demo:

1. **`Show me total sales last month`** → 8,150  
2. **`Show total sales by region`** → West leads at 3,880  
3. **`Which product had the highest sales?`** → Laptop Pro 14  
4. **`Show total sales by category`** → Electronics is largest at 6,880  
5. **`How many orders did Acme Corp place?`** → 2 orders  

---

## How to test

### Teams chat
Open **Sales Data Agent** in Teams and type the question directly.

### HTTP API (optional)
```bash
curl -sS -X POST "https://<function-app>.azurewebsites.net/api/chat?code=<function-key>" \
  -H "Content-Type: application/json" \
  -d '{"question":"Show me total sales last month"}'
```

### Local
```bash
curl -sS -X POST http://localhost:7071/api/chat \
  -H "Content-Type: application/json" \
  -d '{"question":"Show me total sales last month"}'
```

---

## Pass / fail criteria

| Result | Meaning |
|--------|---------|
| Answer includes the expected number/fact | **Pass** |
| `success: true` in API response | **Pass** |
| Answer is empty or unrelated | **Fail** — check Function App / Fabric Agent |
| `Sorry, I couldn't answer that` or error code | **Fail** — check logs in Application Insights |
| Numbers differ from this doc | **Fail** — dataset may have changed; re-verify warehouse data |

---

## Related docs

- [Solution design](solution-design.md)
- [Teams setup](teams.md)
- [API reference](api.md)
- [Troubleshooting](troubleshooting.md)
