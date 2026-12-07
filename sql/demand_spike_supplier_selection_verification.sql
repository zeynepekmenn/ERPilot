USE ERPilot;
GO

-- Onaylanan Demand Spike PO numarasını buraya yazın.
DECLARE @OrderNumber varchar(50) = 'PO-2026-AI-DS-XXXXXXXX';

-- Seçilen tedarikçi, fiyat ve teslim tarihinin PO'ya işlendiğini doğrular.
SELECT
    po.PurchaseOrderID,
    po.OrderNumber,
    p.ProductName,
    s.SupplierID,
    s.SupplierName,
    s.Email,
    po.Quantity,
    po.UnitCost,
    po.TotalAmount,
    po.Status,
    po.OrderDate,
    po.ExpectedDeliveryDate,
    po.CreatedBy
FROM dbo.PurchaseOrders AS po
JOIN dbo.Products AS p ON p.ProductID = po.ProductID
JOIN dbo.Suppliers AS s ON s.SupplierID = po.SupplierID
WHERE po.OrderNumber = @OrderNumber;

-- Bu ürün için arayüzde gösterilebilecek aktif/onaylı seçenekleri doğrular.
SELECT
    ps.ProductSupplierID,
    s.SupplierID,
    s.SupplierName,
    s.Email,
    COALESCE(ps.LeadTimeDays, s.LeadTimeDays) AS LeadTimeDays,
    ps.MinimumOrderQuantity,
    ps.UnitCost AS BaseUnitCost,
    ps.IsPreferred,
    ps.IsApproved,
    s.IsActive
FROM dbo.PurchaseOrders AS po
JOIN dbo.ProductSuppliers AS ps ON ps.ProductID = po.ProductID
JOIN dbo.Suppliers AS s ON s.SupplierID = ps.SupplierID
WHERE po.OrderNumber = @OrderNumber
  AND ps.IsApproved = 1
  AND s.IsActive = 1
ORDER BY
    COALESCE(ps.LeadTimeDays, s.LeadTimeDays),
    ps.UnitCost,
    s.SupplierID;

-- İnsan onayı ve gerçek e-posta gönderim kaydını doğrular.
SELECT
    ar.ApprovalRequestID,
    ar.Status AS ApprovalStatus,
    ar.Amount,
    ar.ResolvedAt,
    oe.OutboundEmailID,
    oe.RecipientEmail,
    oe.Status AS EmailStatus,
    oe.SentAt,
    oe.LastError
FROM dbo.PurchaseOrders AS po
LEFT JOIN dbo.ApprovalRequests AS ar
    ON ar.EntityType = 'PurchaseOrder'
   AND TRY_CONVERT(int, ar.EntityID) = po.PurchaseOrderID
   AND ar.ScenarioName = 'DemandSpike'
LEFT JOIN dbo.OutboundEmails AS oe
    ON oe.RelatedEntityType = 'PurchaseOrder'
   AND oe.RelatedEntityID = po.PurchaseOrderID
WHERE po.OrderNumber = @OrderNumber;
