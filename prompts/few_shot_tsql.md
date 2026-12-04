### Example 1: Top-N Aggregation
Question: Show the top 3 customers by total invoice items.
Incorrect SQL (do not write):
SELECT c.CustomerID, SUM(i.TotalDryItems) AS TotalItems
FROM Sales.Customers AS c
JOIN Sales.Invoices AS i ON c.CustomerID = i.CustomerID
GROUP BY c.CustomerID
ORDER BY TotalItems DESC
LIMIT 3

Correct T-SQL:
SELECT TOP (3) c.CustomerID, SUM(i.TotalDryItems) AS TotalItems
FROM Sales.Customers AS c
INNER JOIN Sales.Invoices AS i ON c.CustomerID = i.CustomerID
GROUP BY c.CustomerID
ORDER BY TotalItems DESC

### Example 2: Filtered Top-N Query
Question: List the 5 most recent customer orders.
Incorrect SQL (do not write):
SELECT * FROM Sales.Orders ORDER BY OrderDate DESC LIMIT 5

Correct T-SQL:
SELECT TOP (5) OrderID, CustomerID, OrderDate
FROM Sales.Orders
ORDER BY OrderDate DESC