/*
  Öztekno Bilişim'i ERPilot Email Delay Test Product ürününe bağlar.
  Tedarikçi zaten varsa kaydı tekrar oluşturmaz.
  Tedarikçi yoksa önce gerçek e-posta ile Python aracını çalıştırın:
  python -m backend.database.ensure_oztekno_supplier --email GERCEK_ADRES
*/

SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRANSACTION;

DECLARE @SupplierID INT;
DECLARE @ProductID INT;

SELECT @SupplierID = SupplierID
FROM Suppliers
WHERE SupplierName = N'Öztekno Bilişim';

IF @SupplierID IS NULL
    THROW 51000, N'Öztekno Bilişim bulunamadı. Gerçek e-posta ile ensure_oztekno_supplier aracını çalıştırın.', 1;

UPDATE Suppliers
SET IsActive = 1,
    LeadTimeDays = 2
WHERE SupplierID = @SupplierID;

SELECT @ProductID = ProductID
FROM Products
WHERE ProductName = N'ERPilot Email Delay Test Product';

IF @ProductID IS NULL
    THROW 51001, N'ERPilot Email Delay Test Product bulunamadı.', 1;

IF EXISTS (
    SELECT 1
    FROM ProductSuppliers
    WHERE ProductID = @ProductID AND SupplierID = @SupplierID
)
BEGIN
    UPDATE ProductSuppliers
    SET UnitCost = 1050.00,
        LeadTimeDays = 2,
        MinimumOrderQuantity = 1,
        IsApproved = 1,
        IsPreferred = 0
    WHERE ProductID = @ProductID AND SupplierID = @SupplierID;
END
ELSE
BEGIN
    INSERT INTO ProductSuppliers (
        ProductID,
        SupplierID,
        UnitCost,
        LeadTimeDays,
        MinimumOrderQuantity,
        IsApproved,
        IsPreferred,
        CreatedAt
    )
    VALUES (
        @ProductID,
        @SupplierID,
        1050.00,
        2,
        1,
        1,
        0,
        GETUTCDATE()
    );
END;

COMMIT TRANSACTION;

SELECT
    s.SupplierID,
    s.SupplierName,
    s.Email,
    s.IsActive,
    p.ProductID,
    p.ProductName,
    ps.UnitCost,
    ps.LeadTimeDays,
    ps.IsApproved
FROM Suppliers s
JOIN ProductSuppliers ps ON ps.SupplierID = s.SupplierID
JOIN Products p ON p.ProductID = ps.ProductID
WHERE s.SupplierID = @SupplierID AND p.ProductID = @ProductID;
