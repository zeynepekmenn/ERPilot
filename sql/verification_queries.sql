/*
ERPilot 3.0 - SQL Server verification queries
These statements are read-only.
*/

-- 1) Every external/API input and its processing result.
SELECT TOP (200)
    InboundEventID,
    IdempotencyKey,
    SourceType,
    EventType,
    SourceReference,
    Status,
    ErrorMessage,
    ReceivedAt,
    ProcessedAt,
    PayloadJSON
FROM InboundEvents
ORDER BY InboundEventID DESC;

-- 2) Completed real sales and their line items.
SELECT TOP (200)
    so.SalesOrderID,
    so.OrderNumber,
    so.OrderDate,
    so.Status,
    so.TotalAmount,
    oi.OrderItemID,
    oi.ProductID,
    p.SKU,
    p.ProductName,
    oi.Quantity,
    oi.UnitPrice,
    oi.LineTotal
FROM SalesOrders AS so
JOIN OrderItems AS oi
    ON oi.SalesOrderID = so.SalesOrderID
JOIN Products AS p
    ON p.ProductID = oi.ProductID
WHERE so.Status = 'Completed'
ORDER BY so.SalesOrderID DESC, oi.OrderItemID;

-- 3) Stock balances and every stock movement.
SELECT
    i.InventoryID,
    p.SKU,
    p.ProductName,
    w.WarehouseName,
    i.QuantityOnHand,
    i.ReservedQuantity,
    i.QuantityOnHand - i.ReservedQuantity AS AvailableQuantity,
    i.LastUpdated
FROM Inventory AS i
JOIN Products AS p ON p.ProductID = i.ProductID
JOIN Warehouses AS w ON w.WarehouseID = i.WarehouseID
ORDER BY p.SKU, w.WarehouseName;

SELECT TOP (500)
    sm.StockMovementID,
    sm.MovementDate,
    sm.MovementType,
    sm.ProductID,
    sm.WarehouseID,
    sm.Quantity,
    sm.ReferenceType,
    sm.ReferenceID,
    sm.Notes
FROM StockMovements AS sm
ORDER BY sm.StockMovementID DESC;

-- 4) Demand Spike: real sale -> real emergency PO.
SELECT TOP (200)
    po.PurchaseOrderID,
    po.OrderNumber,
    po.ProductID,
    p.ProductName,
    po.SupplierID,
    s.SupplierName,
    po.Quantity,
    po.UnitCost,
    po.TotalAmount,
    po.Status,
    po.ExpectedDeliveryDate,
    po.CreatedBy
FROM PurchaseOrders AS po
JOIN Products AS p ON p.ProductID = po.ProductID
JOIN Suppliers AS s ON s.SupplierID = po.SupplierID
WHERE po.CreatedBy LIKE 'ERPilot:DemandSpike:REAL:%'
ORDER BY po.PurchaseOrderID DESC;

-- 5) Supplier Delay: source PO status/date and alternative PO.
SELECT TOP (200)
    po.PurchaseOrderID,
    po.OrderNumber,
    po.Status,
    po.ExpectedDeliveryDate,
    po.ProductID,
    po.SupplierID,
    po.Quantity,
    po.CreatedBy
FROM PurchaseOrders AS po
WHERE po.Status = 'Delayed'
   OR po.CreatedBy LIKE 'ERPilot:SupplierDelay:REAL:%'
ORDER BY po.PurchaseOrderID DESC;

-- 6) Every supplier email, including rejected and failed messages.
SELECT TOP (200)
    SupplierMessageID,
    IMAPUID,
    InternetMessageID,
    SenderEmail,
    Subject,
    PurchaseOrderNumber,
    EventType,
    ParserSource,
    SenderVerified,
    ProcessingStatus,
    ErrorMessage,
    ReceivedAt,
    ProcessedAt
FROM SupplierMessages
ORDER BY SupplierMessageID DESC;

-- 7) Price Anomaly: proposal, unchanged approved cost, hold and approval.
SELECT TOP (200)
    pp.PriceProposalID,
    po.OrderNumber,
    po.Status AS PurchaseOrderStatus,
    po.UnitCost AS StoredPurchaseOrderUnitCost,
    pp.OldUnitCost,
    pp.ProposedUnitCost,
    pp.IncreasePercentage,
    pp.Currency,
    pp.Status AS ProposalStatus,
    pp.Source,
    pp.SourceReference,
    pp.CreatedAt
FROM PriceProposals AS pp
JOIN PurchaseOrders AS po
    ON po.PurchaseOrderID = pp.PurchaseOrderID
ORDER BY pp.PriceProposalID DESC;

SELECT TOP (200)
    ApprovalRequestID,
    ScenarioName,
    ActionName,
    EntityType,
    EntityID,
    SourceReference,
    Amount,
    Currency,
    Status,
    Reason,
    RequestedBy,
    CreatedAt,
    ResolvedAt
FROM ApprovalRequests
ORDER BY ApprovalRequestID DESC;

-- 8) Agent decisions and concrete ERP actions.
SELECT TOP (200)
    ActionID,
    ActionKey,
    ScenarioName,
    ActionName,
    EntityType,
    EntityID,
    SourceReference,
    Status,
    CreatedAt,
    CompletedAt,
    ResultJSON
FROM ERPActions
ORDER BY ActionID DESC;

SELECT TOP (200)
    DecisionLogID,
    ProductID,
    ScenarioName,
    Decision,
    Status,
    CreatedAt,
    Reason
FROM DecisionLogs
ORDER BY DecisionLogID DESC;

-- 9) Before/after audit trail for all operational mutations.
SELECT TOP (500)
    AuditEventID,
    CorrelationID,
    EventType,
    EntityType,
    EntityID,
    Operation,
    Actor,
    Source,
    SourceReference,
    BeforeJSON,
    AfterJSON,
    MetadataJSON,
    CreatedAt
FROM AuditEvents
ORDER BY AuditEventID DESC;

-- 10) Each full rules-engine run.
SELECT TOP (100)
    RuleRunID,
    CorrelationID,
    TriggerSource,
    Status,
    DemandSpikeCount,
    SupplierDelayCount,
    PriceAnomalyCount,
    ActionCount,
    ErrorMessage,
    StartedAt,
    CompletedAt
FROM RuleRuns
ORDER BY RuleRunID DESC;

-- 11) Persistent alerts displayed by the frontend.
SELECT TOP (200)
    AlertID,
    ExecutionID,
    DecisionLogID,
    ScenarioName,
    Severity,
    Title,
    Message,
    Status,
    EntityType,
    EntityID,
    SourceReference,
    CreatedAt
FROM AgentAlerts
ORDER BY AlertID DESC;

-- 12) Current product and purchase-order scale (no 10/6 limit).
SELECT COUNT(*) AS ProductCount
FROM Products;

SELECT COUNT(*) AS PurchaseOrderCount
FROM PurchaseOrders;
