import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import "./App.css";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(
  /\/$/,
  "",
);

async function apiFetch(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    credentials: "include",
  });
  if (response.status === 401 && !String(path).endsWith("/auth/login")) {
    window.dispatchEvent(new Event("erpilot:unauthorized"));
  }
  return response;
}

const navigation = [
  { id: "overview", label: "Ana Sayfa", icon: "AS", section: "Operasyon Merkezi" },
  { id: "approvals", label: "Onay Merkezi", icon: "ON", section: "Operasyon Merkezi" },
  { id: "mail", label: "Gelen Mailler", icon: "GM", section: "Kayıtlar" },
  { id: "actions", label: "Ajan Aksiyonları", icon: "AA", section: "Kayıtlar" },
  { id: "inventory", label: "Depo & Stok", icon: "DS", section: "Canlı SQL" },
];

const scenarioLabels = {
  DemandSpike: "Talep Patlaması",
  SupplierDelay: "Tedarikçi Gecikmesi",
  PriceAnomaly: "Fiyat Anomalisi",
  SupplierQualityIssue: "Tedarikçi Kalite Sorunu",
};

const statusLabels = {
  Completed: "Tamamlandı",
  Running: "Çalışıyor",
  Disabled: "Devre Dışı",
  Connected: "Bağlı",
  Processed: "İşlendi",
  PendingApproval: "Onay Bekliyor",
  Pending: "Bekliyor",
  Ordered: "Sipariş Verildi",
  Approved: "Onaylandı",
  Shipped: "Sevk Edildi",
  PartiallyDelivered: "Kısmi Teslim",
  Delivered: "Teslim Edildi",
  OnHold: "Beklemeye Alındı",
  Delayed: "Gecikiyor",
  Received: "Alındı",
  Parsed: "Ayrıştırıldı",
  NeedsReview: "İnsan İncelemesi",
  Rejected: "Reddedildi",
  Skipped: "Atlandı",
  Failed: "Başarısız",
  Duplicate: "Tekrar Kayıt",
  Cancelled: "İptal Edildi",
  AcceptedDelay: "Gecikme Kabul Edildi",
  RejectedDelay: "Gecikme Reddedildi",
  ApprovedAlternative: "Alternatif Onaylandı",
  AcceptedPrice: "Yeni Fiyat Kabul Edildi",
  RejectedPrice: "Fiyat Artışı Reddedildi",
  RejectedForAlternative: "Alternatife Geçildi",
  AwaitingApproval: "Onay Sonrası Gönderilecek",
  NotConfigured: "Yapılandırılmadı",
  Sent: "Gönderildi",
  Critical: "Kritik",
  High: "Yüksek",
  Medium: "Orta",
  Warning: "Uyarı",
  Low: "Düşük",
  Info: "Bilgi",
  Success: "Başarılı",
  Error: "Hata",
  Active: "Aktif",
  Inactive: "Pasif",
  Insert: "Eklendi",
  Update: "Güncellendi",
};

const actionLabels = {
  CreatePurchaseOrder: "Satın alma siparişi oluştur",
  CreateEmergencyPurchaseOrder: "Acil satın alma siparişi oluştur",
  UpdateDeliveryDate: "Teslimat tarihini güncelle",
  HandleSupplierDelay: "Tedarikçi gecikmesini işle",
  ReviewPrice: "Fiyat önerisini incelemeye gönder",
  HoldPurchaseOrder: "Satın alma siparişini beklemeye al",
  ResolveSupplierDelay: "Tedarikçi gecikmesi kararını uygula",
  ApprovePurchaseOrder: "Acil satın alma siparişini onayla",
  ApproveSupplierPrice: "Tedarikçi fiyat kararını ver",
  RequestManualReview: "İnsan incelemesi iste",
  MitigateSupplierDelayRisk: "Tedarikçi gecikmesi riskini azalt",
  HoldPurchaseOrderAndRequestApproval: "Siparişi beklet ve onay iste",
  UpdateDeliveryDateAndMitigateRisk: "Teslimat tarihini güncelle ve riski azalt",
  RequestManagerApproval: "Yönetici onayı iste",
  ReviewPriceIncrease: "Fiyat artışını incele",
  NoAction: "ERP değişikliği gerekmiyor",
};

const eventLabels = {
  AutonomousPurchaseOrderCreated: "Yeni satın alma siparişi",
  SupplierDelayApprovalRequested: "Gecikme için insan onayı istendi",
  SupplierDelayApplied: "Onaylanan gecikme siparişe işlendi",
  SupplierDelayRejected: "Gecikme bildirimi reddedildi",
  SupplierDelayLegacyChangeReverted: "Eski erken PO değişikliği geri alındı",
  SupplierPriceProposalReceived: "Tedarikçi fiyat önerisi",
  PurchaseOrderHeldForPriceAnomaly: "Sipariş beklemeye alındı",
  SupplierPriceReviewRequested: "Fiyat inceleme talebi",
  PriceProposalSentForApproval: "Fiyat onaya gönderildi",
  PriceAnomalyManualReviewRequested: "Fiyat maili insan incelemesine alındı",
  PriceAnomalyAccepted: "Yeni fiyat kabul edildi",
  PriceAnomalyRejected: "Fiyat artışı reddedildi",
  PriceAlternativeOrderCreated: "Alternatif fiyat siparişi oluşturuldu",
  PriceSourceOrderCancelled: "Eski fiyat siparişi iptal edildi",
  ApprovalRequestCreated: "Onay talebi oluşturuldu",
  SupplierDelayWaitApproved: "Gecikmeli siparişi bekleme onayı",
  SupplierDelayReplacementOrderCreated: "Alternatif tedarikçiye yeni sipariş",
  SupplierDelaySourceOrderCancelled: "Eski sipariş iptal edildi",
  SupplierPurchaseOrderEmailSent: "Tedarikçi sipariş e-postası",
  SupplierPurchaseOrderEmailNotSent: "Tedarikçi e-postası gönderilemedi",
  SupplierPurchaseOrderEmailQueued: "Tedarikçi e-postası SQL kuyruğuna alındı",
  InventoryAdjusted: "Stok güncellendi",
  SalesOrderCompleted: "Satış tamamlandı",
  AgentAlertCreated: "Ajan uyarısı oluşturuldu",
  CompletedSaleReceived: "Tamamlanan satış alındı",
  CompletedSaleRecorded: "Tamamlanan satış kaydedildi",
  ERPActionRecorded: "ERP aksiyonu kaydedildi",
  InventoryAdjustmentRequested: "Stok güncellemesi istendi",
  PurchaseOrderCreated: "Satın alma siparişi oluşturuldu",
  PurchaseOrderReceived: "Satın alma siparişi alındı",
  RuleEngineRunCompleted: "Kural motoru çalışması tamamlandı",
  SaleInventoryIssued: "Satış stoku düşüldü",
  SupplierDeliveryDelay: "Tedarikçi teslimat gecikmesi",
  SupplierPriceProposal: "Tedarikçi fiyat önerisi",
};

const fieldLabels = {
  status: "Durum",
  expected_delivery_date: "Beklenen teslimat",
  order_number: "Sipariş no",
  quantity: "Miktar",
  unit_cost: "Birim maliyet",
  total_amount: "Toplam tutar",
  supplier_id: "Tedarikçi ID",
  supplier_name: "Tedarikçi",
  product_id: "Ürün ID",
  product_name: "Ürün",
  approval_request_id: "Onay talebi",
  purchase_order_id: "Satın alma ID",
  proposed_unit_cost: "Önerilen birim maliyet",
  old_unit_cost: "Önceki birim maliyet",
  increase_percentage: "Artış oranı",
  quantity_on_hand: "Eldeki stok",
  reserved_quantity: "Rezerve stok",
  available_quantity: "Kullanılabilir stok",
  outbound_email_id: "Giden e-posta ID",
  recipient_email: "Alıcı e-posta",
  recipient: "Alıcı",
  subject: "Konu",
  message: "Mesaj",
  sent_at: "Gönderilme zamanı",
  created_at: "Oluşturulma zamanı",
  updated_at: "Güncellenme zamanı",
  related_entity_type: "İlgili kayıt türü",
  related_entity_id: "İlgili kayıt ID",
  source_reference: "Kaynak referansı",
};

const entityLabels = {
  PurchaseOrder: "Satın Alma Siparişi",
  OutboundEmail: "Giden E-posta",
  ApprovalRequest: "Onay Talebi",
  Inventory: "Stok",
  SupplierMessage: "Tedarikçi Mesajı",
  SalesOrder: "Satış Siparişi",
  PriceProposal: "Fiyat Önerisi",
};

const operationLabels = {
  INSERT: "EKLEME",
  UPDATE: "GÜNCELLEME",
  DELETE: "SİLME",
  EMAIL: "E-POSTA",
};

const exactUiTranslations = {
  "The automatically generated purchase order exceeds the configured autonomous financial limit.":
    "Otomatik oluşturulan satın alma siparişi, tanımlı otonom finansal limiti aşıyor.",
  "No active approved supplier is available for the product.":
    "Bu ürün için aktif ve onaylı tedarikçi bulunmuyor.",
  "No active approved supplier offer is available for the product.":
    "Bu ürün için aktif ve onaylı tedarikçi teklifi bulunmuyor.",
  "Supplier email was not sent because the purchase order is awaiting approval.":
    "Satın alma siparişi onay beklediği için tedarikçi e-postası gönderilmedi.",
  "A critical demand spike was detected.": "Kritik bir talep patlaması algılandı.",
  "A delivery delay email was detected, but the delivery dates could not be calculated reliably.":
    "Teslimat gecikmesi e-postası algılandı ancak teslimat tarihleri güvenilir biçimde hesaplanamadı.",
  "A supplier price increase was detected, but the old or new price is missing or invalid.":
    "Tedarikçi fiyat artışı algılandı ancak eski veya yeni fiyat eksik ya da geçersiz.",
  "Purchase order was not found in ERP.":
    "Satın alma siparişi ERP'de bulunamadı.",
  "DecisionLog could not be saved.": "Karar Kaydı kaydedilemedi.",
  "AgentExecution could not be saved.": "Ajan Çalıştırması kaydedilemedi.",
  "No ERP mutation was required.": "ERP kaydında değişiklik gerekmedi.",
};

function translateUiText(value) {
  if (value === null || value === undefined) return value;
  const original = String(value);
  const trimmed = original.trim();
  if (!trimmed) return original;
  if (exactUiTranslations[trimmed]) return exactUiTranslations[trimmed];

  let translated = trimmed;
  translated = translated.replace(
    /Emergency purchase order (\S+) was created in ERP for (\d+) unit\(s\) of (.+?) from (.+?)\. Status: ([^.]+)\. Supplier email: ([^.]+)\.?$/i,
    (_, orderNumber, quantity, product, supplier, status, emailStatus) =>
      `Acil satın alma siparişi ${orderNumber}, ERP'de ${product} ürünü için ${supplier} tedarikçisinden ${quantity} adet olarak oluşturuldu. Durum: ${labelFor(status, statusLabels)}. Tedarikçi e-postası: ${labelFor(emailStatus, statusLabels)}.`,
  );
  translated = translated.replace(
    /The latest unit cost for (.+?) on (\S+) is ([\d.]+); this is ([\d.]+)% above the historical average of ([\d.]+)\.?/i,
    (_, product, orderNumber, latestCost, percentage, average) =>
      `${orderNumber} siparişindeki ${product} ürününün son birim maliyeti ${latestCost}; bu değer ${average} tutarındaki geçmiş ortalamanın %${percentage} üzerinde.`,
  );
  translated = translated.replace(
    /(.+?) has not delivered (\S+); the expected delivery date passed (\d+) day\(s\) ago\.?/i,
    (_, supplier, orderNumber, days) =>
      `${supplier}, ${orderNumber} siparişini teslim etmedi; beklenen teslimat tarihinin üzerinden ${days} gün geçti.`,
  );
  translated = translated.replace(
    /(\S+) for (.+?) is (\d+) day\(s\) overdue\.?/i,
    (_, orderNumber, product, days) =>
      `${product} için ${orderNumber} siparişi ${days} gün gecikti.`,
  );
  translated = translated.replace(
    /A ([\d.]+)% purchase-price anomaly was detected for (.+?)\.?/i,
    (_, percentage, product) =>
      `${product} için %${percentage} oranında satın alma fiyatı anomalisi algılandı.`,
  );
  translated = translated.replace(
    /(.+?) postponed the delivery of (\d+) unit\(s\) of (.+?) by (\d+) day\(s\)\.?/i,
    (_, supplier, quantity, product, days) =>
      `${supplier}, ${product} ürününden ${quantity} adedin teslimatını ${days} gün erteledi.`,
  );
  translated = translated.replace(
    /(.+?) increased the unit price of (.+?) from (.+?) (\S+) to (.+?) (\S+)\. The increase is ([\d.]+)%\.?/i,
    (_, supplier, product, oldPrice, oldCurrency, newPrice, newCurrency, percentage) =>
      `${supplier}, ${product} ürününün birim fiyatını ${oldPrice} ${oldCurrency} tutarından ${newPrice} ${newCurrency} tutarına yükseltti. Artış oranı %${percentage}.`,
  );
  translated = translated.replace(
    /The supplier proposed ([\d.]+) (\S+) for (.+?); the stored ERP unit cost is ([\d.]+)\. The increase is ([\d.]+)%\.?/i,
    (_, proposed, currency, product, stored, percentage) =>
      `Tedarikçi ${product} için ${proposed} ${currency} teklif etti; ERP'de kayıtlı birim maliyet ${stored}. Artış oranı %${percentage}.`,
  );
  translated = translated.replace(
    /Purchase order (\S+) from (.+?) for (.+?) is delayed by (\d+) day\(s\)\.?/i,
    (_, orderNumber, supplier, product, days) =>
      `${supplier} tedarikçisinden ${product} için verilen ${orderNumber} satın alma siparişi ${days} gün gecikti.`,
  );
  translated = translated.replace(
    /Supplier price proposal (\d+) for (\S+) was recorded and sent for approval\. The purchase order price and status were not changed because the critical hold threshold was not met\.?/i,
    (_, proposalId, orderNumber) =>
      `${orderNumber} siparişine ait ${proposalId} numaralı tedarikçi fiyat önerisi kaydedildi ve onaya gönderildi. Kritik bekletme eşiği aşılmadığı için sipariş fiyatı ve durumu değiştirilmedi.`,
  );
  translated = translated.replace(
    /(.+?) was recorded for an authorized manual workflow; no automatic financial mutation was made\.?/i,
    (_, action) =>
      `${labelFor(action, actionLabels)} yetkili insan iş akışı için kaydedildi; otomatik finansal değişiklik yapılmadı.`,
  );
  translated = translated.replace(
    /(.+?) sold (\d+) units in the last (\d+) hours while only (\d+) units remain in stock\.?/i,
    (_, product, sold, hours, remaining) =>
      `${product} son ${hours} saatte ${sold} adet satıldı; stokta yalnızca ${remaining} adet kaldı.`,
  );
  translated = translated.replace(
    /Existing ERPilot replenishment order (\S+) was reused; no duplicate purchase order was created\.?/i,
    (_, orderNumber) =>
      `Mevcut ERPilot ikmal siparişi ${orderNumber} yeniden kullanıldı; yinelenen satın alma siparişi oluşturulmadı.`,
  );
  translated = translated.replace(
    /Delivery date for (\S+) was updated to ([^.]+)\.?/i,
    (_, orderNumber, date) =>
      `${orderNumber} siparişinin teslimat tarihi ${date} olarak güncellendi.`,
  );
  translated = translated
    .replaceAll("Demand Spike", "Talep Patlaması")
    .replaceAll("Demand spike", "Talep patlaması")
    .replaceAll("Supplier Delay", "Tedarikçi Gecikmesi")
    .replaceAll("Supplier delay", "Tedarikçi gecikmesi")
    .replaceAll("Price Anomaly", "Fiyat Anomalisi")
    .replaceAll("Price anomaly", "Fiyat anomalisi")
    .replaceAll("ActionKey:", "Aksiyon anahtarı:")
    .replace(/\bAwaitingApproval\b/g, "Onay Sonrası Gönderilecek")
    .replace(/\bPendingApproval\b/g, "Onay Bekliyor")
    .replace(/\bCompleted\b/g, "Tamamlandı")
    .replace(/\bApproved\b/g, "Onaylandı")
    .replace(/\bRejected\b/g, "Reddedildi")
    .replace(/\bOrdered\b/g, "Sipariş Verildi")
    .replace(/\bSent\b/g, "Gönderildi")
    .replace(/\bPending\b/g, "Bekliyor")
    .replace(/\bFailed\b/g, "Başarısız");
  return translated;
}

function formatDate(value, withTime = true) {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return new Intl.DateTimeFormat("tr-TR", {
    dateStyle: "medium",
    ...(withTime ? { timeStyle: "short" } : {}),
  }).format(parsed);
}

function formatMoney(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "—";
  return new Intl.NumberFormat("tr-TR", {
    style: "currency",
    currency: "TRY",
    maximumFractionDigits: 2,
  }).format(numeric);
}

function formatValue(key, value) {
  if (value === null || value === undefined || value === "") return "—";
  if (key.includes("date") || key.endsWith("_at")) return formatDate(value);
  if (["unit_cost", "total_amount", "proposed_unit_cost", "old_unit_cost"].includes(key)) {
    return formatMoney(value);
  }
  if (key === "increase_percentage") return `%${Number(value).toFixed(2)}`;
  if (typeof value === "boolean") return value ? "Evet" : "Hayır";
  if (typeof value === "object") return "Ayrıntı kaydedildi";
  return translateUiText(value);
}

function labelFor(value, mapping = {}) {
  if (!value) return "—";
  if (mapping[value]) return mapping[value];
  return String(value)
    .replace(/[_-]+/g, " ")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .trim();
}

function normalizeSearchText(value) {
  return String(value ?? "")
    .toLocaleLowerCase("tr-TR")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/ı/g, "i")
    .replace(/[^a-z0-9çğıöşü]+/gi, " ")
    .trim();
}

function statusTone(status) {
  if (["Completed", "Processed", "Delivered", "Approved", "Ordered", "Sent", "AcceptedDelay", "AcceptedPrice", "ApprovedAlternative"].includes(status)) {
    return "success";
  }
  if (["PendingApproval", "Pending", "OnHold", "Delayed", "NeedsReview", "AwaitingApproval"].includes(status)) {
    return "warning";
  }
  if (["Failed", "Rejected", "RejectedDelay", "RejectedPrice", "Critical", "Cancelled"].includes(status)) {
    return "danger";
  }
  return "neutral";
}

function severityTone(severity) {
  if (severity === "Critical") return "danger";
  if (severity === "Warning") return "warning";
  if (severity === "High") return "navy";
  return "neutral";
}

function Badge({ value, tone }) {
  const resolvedTone = tone || statusTone(value);
  return (
    <span className={`badge badge--${resolvedTone}`}>
      <span className="badge__dot" />
      {labelFor(value, statusLabels)}
    </span>
  );
}

function EmptyState({ title, children }) {
  return (
    <div className="empty-state">
      <div className="empty-state__icon">○</div>
      <strong>{title}</strong>
      <p>{children}</p>
    </div>
  );
}

function UiIcon({ name }) {
  const paths = {
    trend: (
      <>
        <path d="M4 17 10 11l4 4 6-7" />
        <path d="M14 8h6v6" />
      </>
    ),
    truck: (
      <>
        <path d="M3 6h11v10H3z" />
        <path d="M14 10h4l3 3v3h-7z" />
        <circle cx="7" cy="18" r="2" />
        <circle cx="18" cy="18" r="2" />
      </>
    ),
    tag: (
      <>
        <path d="M4 5h7l9 9-6 6-9-9z" />
        <circle cx="8.5" cy="8.5" r="1.25" />
      </>
    ),
    action: <path d="M13 2 5 13h6l-1 9 8-12h-6z" />,
    mail: (
      <>
        <rect x="3" y="5" width="18" height="14" rx="2" />
        <path d="m4 7 8 6 8-6" />
      </>
    ),
    approval: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v6l4 2" />
      </>
    ),
    stock: (
      <>
        <path d="M4 7 12 3l8 4-8 4z" />
        <path d="m4 12 8 4 8-4M4 17l8 4 8-4" />
      </>
    ),
  };

  return (
    <svg className="ui-icon" viewBox="0 0 24 24" aria-hidden="true">
      {paths[name] || paths.action}
    </svg>
  );
}

function MetricCard({ label, value, note, tone, icon = "action" }) {
  return (
    <article className={`metric-card metric-card--${tone}`}>
      <div className="metric-card__icon"><UiIcon name={icon} /></div>
      <div>
        <p className="metric-card__label">{label}</p>
        <p className="metric-card__value">{value}</p>
        <p className="metric-card__note">{note}</p>
      </div>
    </article>
  );
}

function WorkflowTimeline({ steps = [] }) {
  if (!steps.length) return null;
  return (
    <section className="workflow-timeline" aria-label="Tedarikçi gecikmesi iş akışı">
      <div className="workflow-timeline__heading">
        <span>Uçtan uca süreç</span>
        <strong>Mailden satın alma siparişine</strong>
      </div>
      <div className="workflow-timeline__steps">
        {steps.map((step, index) => (
          <article
            className={`workflow-step workflow-step--${statusTone(step.status)}`}
            key={step.key}
          >
            <span className="workflow-step__number">
              {step.status === "Completed" || step.status === "Sent" ? "✓" : index + 1}
            </span>
            <div>
              <strong>{translateUiText(step.label)}</strong>
              <small>{translateUiText(step.detail)}</small>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function SectionBlock({ eyebrow, title, children, muted = false, className = "" }) {
  return (
    <section className={`detail-block${muted ? " detail-block--muted" : ""}${
      className ? ` ${className}` : ""
    }`}>
      <p className="detail-block__eyebrow">{eyebrow}</p>
      {title && <h4>{title}</h4>}
      <div className="detail-block__body">{children}</div>
    </section>
  );
}

function KeyValueChanges({ effect }) {
  const before = effect.before || {};
  const after = effect.after || {};
  const keys = Array.from(
    new Set([...Object.keys(before), ...Object.keys(after)]),
  ).filter((key) => !["action_key", "request_key"].includes(key));

  if (!keys.length) {
    return (
      <p className="effect-card__empty">
        SQL hareketi kaydedildi; alan ayrıntısı bulunmuyor.
      </p>
    );
  }

  return (
    <div className="change-grid">
      {keys.map((key) => (
        <div className="change-row" key={key}>
          <span className="change-row__label">
            {fieldLabels[key] || labelFor(key)}
          </span>
          <span className="change-row__before">
            {formatValue(key, before[key])}
          </span>
          <span className="change-row__arrow">→</span>
          <span className="change-row__after">
            {formatValue(key, after[key])}
          </span>
        </div>
      ))}
    </div>
  );
}

function ActivityCard({ activity, defaultOpen = false, onResolved }) {
  const [open, setOpen] = useState(defaultOpen);
  const [selectedSupplierId, setSelectedSupplierId] = useState("");
  const [selectedDemandSupplierId, setSelectedDemandSupplierId] =
    useState("");
  const [submittingChoice, setSubmittingChoice] = useState("");
  const [approvalError, setApprovalError] = useState("");
  const [confirmation, setConfirmation] = useState(false);
  const { alert, mail, order, agent, erp_action: erpAction, sql_effects: sqlEffects } =
    activity;
  const approval = activity.supplier_delay_approval;
  const priceApproval = activity.price_anomaly_approval;
  const demandApproval = activity.demand_spike_approval;
  const approvalPending = approval?.status === "Pending";
  const priceApprovalPending = priceApproval?.status === "Pending";
  const demandApprovalPending = demandApproval?.status === "Pending";
  const legacyPreapprovalChange = Boolean(
    approval?.legacy_preapproval_change,
  );
  const alternatives = approval?.alternative_suppliers || [];
  const demandSupplierOptions = useMemo(
    () => demandApproval?.supplier_options || [],
    [demandApproval],
  );
  const recommendedDemandSupplierId =
    demandApproval?.recommended_supplier_id;

  useEffect(() => {
    if (!demandApprovalPending || !demandSupplierOptions.length) return;
    const currentSelectionIsValid = demandSupplierOptions.some(
      (supplier) =>
        String(supplier.supplier_id) ===
        String(selectedDemandSupplierId),
    );
    if (!currentSelectionIsValid) {
      const recommendedId =
        recommendedDemandSupplierId ??
        demandSupplierOptions.find((supplier) => supplier.recommended)
          ?.supplier_id ??
        demandSupplierOptions[0].supplier_id;
      setSelectedDemandSupplierId(String(recommendedId));
    }
  }, [
    demandApprovalPending,
    demandApproval?.approval_request_id,
    recommendedDemandSupplierId,
    demandSupplierOptions,
    selectedDemandSupplierId,
  ]);

  async function resolveSupplierDelay(choice) {
    if (choice === "order_from_alternative" && !selectedSupplierId) {
      setApprovalError("Önce alternatif tedarikçiyi seçmelisin.");
      return;
    }
    setSubmittingChoice(choice);
    setApprovalError("");
    try {
      const response = await apiFetch(
        `${API_BASE_URL}/supplier-delay-approvals/${approval.approval_request_id}/resolve`,
        {
          method: "POST",
          headers: {
            Accept: "application/json",
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            choice,
            supplier_id:
              choice === "order_from_alternative"
                ? Number(selectedSupplierId)
                : null,
            actor: "ERP Kullanıcısı",
          }),
        },
      );
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 401) {
          window.sessionStorage.removeItem("erpilot-api-key");
        }
        throw new Error(body.detail || `HTTP ${response.status}`);
      }
      await onResolved?.();
      setConfirmation(false);
    } catch (requestError) {
      setApprovalError(
        translateUiText(requestError.message) || "Karar uygulanamadı.",
      );
    } finally {
      setSubmittingChoice("");
    }
  }

  async function resolvePriceAnomaly(choice) {
    setSubmittingChoice(choice);
    setApprovalError("");
    try {
      const response = await apiFetch(
        `${API_BASE_URL}/price-anomaly-approvals/${priceApproval.approval_request_id}/resolve`,
        {
          method: "POST",
          headers: { Accept: "application/json", "Content-Type": "application/json" },
          body: JSON.stringify({
            choice,
            actor: "ERP Kullanıcısı",
          }),
        },
      );
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
      await onResolved?.();
      setConfirmation(false);
    } catch (requestError) {
      setApprovalError(
        translateUiText(requestError.message) || "Fiyat kararı uygulanamadı.",
      );
    } finally {
      setSubmittingChoice("");
    }
  }

  async function resolveDemandSpike(choice) {
    if (choice === "approve_order" && !selectedDemandSupplierId) {
      setApprovalError("Siparişi onaylamadan önce tedarikçiyi seçmelisin.");
      return;
    }
    setSubmittingChoice(choice);
    setApprovalError("");
    try {
      const response = await apiFetch(
        `${API_BASE_URL}/demand-spike-approvals/${demandApproval.approval_request_id}/resolve`,
        {
          method: "POST",
          headers: { Accept: "application/json", "Content-Type": "application/json" },
          body: JSON.stringify({
            choice,
            supplier_id:
              choice === "approve_order"
                ? Number(selectedDemandSupplierId)
                : null,
            actor: "ERP Kullanıcısı",
          }),
        },
      );
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
      await onResolved?.();
    } catch (requestError) {
      setApprovalError(
        translateUiText(requestError.message) ||
          "Talep Patlaması kararı uygulanamadı.",
      );
    } finally {
      setSubmittingChoice("");
    }
  }

  return (
    <article className={`activity-card activity-card--${severityTone(alert.severity)}`}>
      <button
        type="button"
        className="activity-card__header"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        <span className={`activity-card__signal signal--${severityTone(alert.severity)}`}>
          {alert.status === "Completed" ? "✓" : "!"}
        </span>
        <span className="activity-card__heading">
          <span className="activity-card__meta">
            {labelFor(agent.scenario_name, scenarioLabels)} ·{" "}
            {formatDate(alert.created_at)}
          </span>
          <strong>{translateUiText(alert.title)}</strong>
          <span>{translateUiText(alert.message)}</span>
        </span>
        <span className="activity-card__status">
          <Badge value={alert.status} />
          <span className={`chevron${open ? " chevron--open" : ""}`}>⌄</span>
        </span>
      </button>

      {open && (
        <div className="activity-card__content">
          <WorkflowTimeline steps={activity.workflow} />
          <div className="detail-grid">
            <SectionBlock
              eyebrow="Mailden Gelen Ana Fikir"
              title={mail?.subject || "E-posta kaynaklı değil"}
              className={
                agent.scenario_name === "PriceAnomaly" ? "detail-block--full" : ""
              }
            >
              {mail ? (
                <>
                  <p>{translateUiText(mail.summary)}</p>
                  <div className="inline-meta">
                    <span>{mail.sender_email}</span>
                    <span>{formatDate(mail.received_at)}</span>
                    <span>
                      Gönderen:{" "}
                      {mail.sender_verified ? "Doğrulandı" : "Doğrulanmadı"}
                    </span>
                  </div>
                </>
              ) : (
                <p>
                  Bu aksiyon bir tedarikçi e-postasından değil, ERP satış/kural
                  olayından tetiklendi.
                </p>
              )}
            </SectionBlock>

            {agent.scenario_name === "PriceAnomaly" && (
              <div className="ai-insight ai-insight--price">
                <span className="ai-insight__icon">AI</span>
                <div>
                  <p>AI INSIGHT · FİYAT ARTIŞININ OLASI NEDENİ</p>
                  <strong>
                    {translateUiText(mail?.price_cause_insight) ||
                      "Maildeki ürün ve fiyat verileri neden analizi için yeterli değil."}
                  </strong>
                </div>
              </div>
            )}

            <SectionBlock
              eyebrow="Sipariş Durumu"
              title={order?.order_number || "Bağlı sipariş yok"}
            >
              {order ? (
                <dl className="compact-list">
                  <div>
                    <dt>Güncel durum</dt>
                    <dd><Badge value={order.status} /></dd>
                  </div>
                  <div>
                    <dt>Ürün</dt>
                    <dd>{order.product_name || "—"}</dd>
                  </div>
                  <div>
                    <dt>Tedarikçi</dt>
                    <dd>{order.supplier_name || "—"}</dd>
                  </div>
                  <div>
                    <dt>Beklenen teslimat</dt>
                    <dd>{formatDate(order.expected_delivery_date, false)}</dd>
                  </div>
                </dl>
              ) : (
                <p>Bu aksiyonla doğrudan bağlanmış bir satın alma siparişi yok.</p>
              )}
            </SectionBlock>

            <SectionBlock
              eyebrow="Ajanın Kararı"
              title={labelFor(agent.decision, actionLabels)}
            >
              <p>{translateUiText(agent.reason || agent.reasoning) || "Karar gerekçesi kaydedilmedi."}</p>
              <div className="inline-meta">
                <span>Öncelik: {labelFor(agent.priority, statusLabels)}</span>
                <span>
                  Güven:{" "}
                  {Number.isFinite(Number(agent.confidence))
                    ? `%${Math.round(Number(agent.confidence) * 100)}`
                    : "—"}
                </span>
                <span>Karar #{agent.decision_log_id}</span>
              </div>
            </SectionBlock>

            <SectionBlock
              eyebrow="Alınan Aksiyon"
              title={labelFor(erpAction?.action_name || agent.tool_name, actionLabels)}
            >
              <p>{translateUiText(agent.tool_result || alert.message)}</p>
              <div className="inline-meta">
                <span>Çalıştırma #{agent.execution_id}</span>
                {erpAction?.action_id && <span>ERP Aksiyonu #{erpAction.action_id}</span>}
                <span>Durum: {labelFor(agent.status, statusLabels)}</span>
              </div>
            </SectionBlock>
          </div>

          <SectionBlock eyebrow="Sistem / SQL Etkisi" muted>
            {sqlEffects.length ? (
              <div className="effect-list">
                {sqlEffects.map((effect) => (
                  <article className="effect-card" key={effect.audit_event_id}>
                    <div className="effect-card__header">
                      <div>
                        <strong>{labelFor(effect.event_type, eventLabels)}</strong>
                        <span>
                          {labelFor(effect.entity_type, entityLabels)} #{effect.entity_id || "—"} ·{" "}
                          {operationLabels[effect.operation] || translateUiText(effect.operation)}
                        </span>
                      </div>
                      <span className="sql-proof">SQL #{effect.audit_event_id}</span>
                    </div>
                    <KeyValueChanges effect={effect} />
                  </article>
                ))}
              </div>
            ) : (
              <p>Bu aksiyon için eşleşen SQL denetim hareketi bulunamadı.</p>
            )}

            {activity.current_inventory?.length > 0 && (
              <div className="inventory-impact">
                <p className="inventory-impact__title">Güncel stok yansıması</p>
                {activity.current_inventory.map((row) => (
                  <div className="inventory-impact__row" key={row.inventory_id}>
                    <div>
                      <strong>{row.product_name}</strong>
                      <span>{row.warehouse_name}</span>
                    </div>
                    <div className="stock-values">
                      <span>Eldeki <strong>{row.quantity_on_hand}</strong></span>
                      <span>Rezerve <strong>{row.reserved_quantity}</strong></span>
                      <span className={row.is_critical ? "is-critical" : ""}>
                        Kullanılabilir <strong>{row.available_quantity}</strong>
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </SectionBlock>

          {demandApproval && (
            <SectionBlock
              eyebrow="Tedarikçi Seçimi ve İnsan Onayı · Talep Patlaması"
              title={
                demandApprovalPending
                  ? "Acil stok siparişi için tedarikçiyi seç"
                  : "Talep Patlaması kararı sonuçlandı"
              }
            >
              <div className="supplier-delay-approval">
                <div className="risk-summary">
                  <div>
                    <span>Yeni PO</span>
                    <strong>{demandApproval.purchase_order?.order_number || "—"}</strong>
                  </div>
                  <div>
                    <span>Miktar</span>
                    <strong>{demandApproval.purchase_order?.quantity ?? "—"} adet</strong>
                  </div>
                  <div>
                    <span>Toplam</span>
                    <strong>{formatMoney(demandApproval.purchase_order?.total_amount)}</strong>
                  </div>
                </div>
                {demandApprovalPending ? (
                  <>
                    <p className="approval-explainer">
                      Kritik stok için PO taslağı SQL'de bekliyor. Aktif ve onaylı
                      tedarikçileri karşılaştır, seçimini yap; onaydan sonra seçilen
                      tedarikçi PO'ya işlenir ve sipariş e-postası gönderilir.
                    </p>
                    {demandApproval.ai_insight && (
                      <div className="demand-ai-insight">
                        <span>AI INSIGHT</span>
                        <p>{translateUiText(demandApproval.ai_insight)}</p>
                      </div>
                    )}
                    <div className="alternative-panel demand-supplier-panel">
                      <div>
                        <strong>Aktif tedarikçi seçenekleri</strong>
                        <span>
                          Teslim süresi önceliklidir; yıldızlı seçenek AI önerisidir,
                          karar sana aittir.
                        </span>
                      </div>
                      {demandSupplierOptions.length ? (
                        <div className="supplier-options">
                          {demandSupplierOptions.map((supplier) => (
                            <label
                              className={`supplier-option demand-supplier-option${
                                String(selectedDemandSupplierId) ===
                                String(supplier.supplier_id)
                                  ? " is-selected"
                                  : ""
                              }${supplier.recommended ? " is-recommended" : ""}`}
                              key={supplier.supplier_id}
                            >
                              <input
                                type="radio"
                                name={`demand-supplier-${demandApproval.approval_request_id}`}
                                value={supplier.supplier_id}
                                checked={
                                  String(selectedDemandSupplierId) ===
                                  String(supplier.supplier_id)
                                }
                                onChange={(event) =>
                                  setSelectedDemandSupplierId(event.target.value)
                                }
                              />
                              <span>
                                <strong>
                                  {supplier.supplier_name}
                                  {supplier.recommended && (
                                    <em>★ AI Önerisi</em>
                                  )}
                                </strong>
                                <small className="supplier-option__lead">
                                  <b>{supplier.lead_time_days} günde teslim</b>
                                  {" · "}
                                  {formatDate(
                                    supplier.expected_delivery_date,
                                    false,
                                  )}
                                </small>
                                <small>
                                  {supplier.quantity} adet · Birim{" "}
                                  {formatMoney(supplier.unit_cost)} · Toplam{" "}
                                  {formatMoney(supplier.total_amount)}
                                </small>
                                {supplier.is_preferred && (
                                  <small>ERP ana tedarikçisi</small>
                                )}
                              </span>
                            </label>
                          ))}
                        </div>
                      ) : (
                        <p className="approval-warning">
                          Bu ürün için aktif ve onaylı tedarikçi bulunamadı.
                        </p>
                      )}
                    </div>
                    <div className="decision-grid">
                      <button
                        className="decision-button decision-button--primary"
                        type="button"
                        disabled={
                          Boolean(submittingChoice) ||
                          !selectedDemandSupplierId ||
                          !demandSupplierOptions.length
                        }
                        onClick={() => resolveDemandSpike("approve_order")}
                      >
                        {submittingChoice === "approve_order"
                          ? "Onaylanıyor…"
                          : "Seçilen tedarikçiyle onayla ve mail at"}
                      </button>
                      <button
                        className="decision-button decision-button--danger"
                        type="button"
                        disabled={Boolean(submittingChoice)}
                        onClick={() => resolveDemandSpike("reject_order")}
                      >
                        {submittingChoice === "reject_order"
                          ? "Reddediliyor…"
                          : "Siparişi reddet"}
                      </button>
                    </div>
                    {approvalError && <p className="approval-error">{approvalError}</p>}
                  </>
                ) : (
                  <div className={`approval-result${demandApproval.status === "Rejected" ? " approval-result--rejected" : ""}`}>
                    <Badge value={demandApproval.status} />
                    <p>{translateUiText(agent.tool_result || alert.message)}</p>
                    {demandApproval.selected_supplier_name && (
                      <p>
                        Seçilen tedarikçi:{" "}
                        <strong>{demandApproval.selected_supplier_name}</strong>
                      </p>
                    )}
                    {demandApproval.supplier_email && (
                      <p>
                        E-posta: <Badge value={demandApproval.supplier_email.status} />{" "}
                        {translateUiText(
                          demandApproval.supplier_email.message ||
                            demandApproval.supplier_email.last_error,
                        )}
                      </p>
                    )}
                  </div>
                )}
              </div>
            </SectionBlock>
          )}

          {approval && (
            <SectionBlock
              eyebrow="Zorunlu İnsan Onayı"
              title={
                approvalPending
                  ? "Tedarikçi gecikmesi kararını ver"
                  : "Tedarikçi gecikmesi kararı sonuçlandı"
              }
            >
              <div className="supplier-delay-approval">
                <div className="risk-summary">
                  <div>
                    <span>Stok riski</span>
                    <strong>
                      {Number(approval.inventory_risk?.shortage_quantity || 0) > 0
                        ? `${approval.inventory_risk.shortage_quantity} adet açık`
                        : "Şu anda açık beklenmiyor"}
                    </strong>
                  </div>
                  <div>
                    <span>Kullanılabilir stok</span>
                    <strong>{approval.inventory_risk?.available_quantity ?? "—"}</strong>
                  </div>
                  <div>
                    <span>Günlük tahmini talep</span>
                    <strong>{approval.inventory_risk?.average_daily_demand ?? "—"}</strong>
                  </div>
                </div>

                {approvalPending ? (
                  <>
                    {approval.sender_verification_warning && (
                      <p className="approval-warning">
                        {translateUiText(approval.sender_verification_warning)}
                      </p>
                    )}
                    <p
                      className={`approval-explainer${
                        legacyPreapprovalChange
                          ? " approval-explainer--legacy"
                          : ""
                      }`}
                    >
                      {legacyPreapprovalChange
                        ? "Bu bekleyen kayıt önceki v4.4 akışında PO'yu onaydan önce güncellemiş. Kabul mevcut değişikliği kesinleştirir; reddet eski PO değerlerini güvenle geri alır; alternatif seçiminde yeni sipariş oluşturulur."
                        : "Mevcut PO henüz değiştirilmedi. Gecikmeyi kabul edebilir, bildirimi reddedebilir veya uygun bir alternatif seçerek yeni sipariş oluşturabilirsin."}
                    </p>
                    <div className="delivery-proposal">
                      <span>
                        {legacyPreapprovalChange
                          ? "Onay öncesi teslimat"
                          : "Mevcut teslimat"}
                        <strong>{formatDate(approval.previous_delivery_date, false)}</strong>
                      </span>
                      <span className="delivery-proposal__arrow">→</span>
                      <span>
                        Tedarikçinin önerdiği tarih
                        <strong>{formatDate(approval.proposed_delivery_date, false)}</strong>
                      </span>
                    </div>
                    <div className="decision-grid">
                      <button
                        className="decision-button decision-button--secondary"
                        type="button"
                        disabled={Boolean(submittingChoice)}
                        onClick={() => resolveSupplierDelay("wait_for_supplier")}
                      >
                        {submittingChoice === "wait_for_supplier"
                          ? "Uygulanıyor…"
                          : "1. Gecikmeyi kabul et"}
                      </button>
                      <button
                        className="decision-button decision-button--danger"
                        type="button"
                        disabled={Boolean(submittingChoice)}
                        onClick={() => resolveSupplierDelay("reject_delay")}
                      >
                        {submittingChoice === "reject_delay"
                          ? "Reddediliyor…"
                          : "2. Gecikmeyi reddet"}
                      </button>
                    </div>

                    <div className="alternative-panel">
                      <div>
                        <strong>3. Alternatif tedarikçiden sipariş oluştur</strong>
                        <span>
                          Yalnız aktif, onaylı ve bu ürünü sağlayan tedarikçiler.
                        </span>
                      </div>
                      {alternatives.length ? (
                        <div className="supplier-options">
                          {alternatives.map((supplier) => (
                            <label
                              className={`supplier-option${
                                String(selectedSupplierId) === String(supplier.supplier_id)
                                  ? " is-selected"
                                  : ""
                              }`}
                              key={supplier.supplier_id}
                            >
                              <input
                                type="radio"
                                name={`supplier-${approval.approval_request_id}`}
                                value={supplier.supplier_id}
                                checked={
                                  String(selectedSupplierId) ===
                                  String(supplier.supplier_id)
                                }
                                onChange={(event) =>
                                  setSelectedSupplierId(event.target.value)
                                }
                              />
                              <span>
                                <strong>
                                  {supplier.supplier_name}
                                  {supplier.recommended && <em>Önerilen</em>}
                                </strong>
                                <small>
                                  {supplier.lead_time_days} gün · {supplier.quantity} adet ·{" "}
                                  {formatMoney(supplier.total_amount)}
                                </small>
                                <small>
                                  {supplier.can_arrive_before_stockout
                                    ? "Stok bitmeden yetişebilir"
                                    : "Tahmini stok bitişinden sonra ulaşabilir"}
                                </small>
                              </span>
                            </label>
                          ))}
                        </div>
                      ) : (
                        <p className="approval-warning">
                          Bu ürün için aktif ve onaylı alternatif tedarikçi bulunamadı.
                        </p>
                      )}
                      <button
                        className="decision-button decision-button--primary"
                        type="button"
                        disabled={Boolean(submittingChoice) || !alternatives.length}
                        onClick={() => setConfirmation(true)}
                      >
                        {submittingChoice === "order_from_alternative"
                          ? "Sipariş oluşturuluyor…"
                          : "Seçilen tedarikçiden yeni sipariş oluştur"}
                      </button>
                      {confirmation && (
                        <div className="decision-confirmation" role="alert">
                          <div>
                            <strong>Bu karar SQL kayıtlarını değiştirecek</strong>
                            <p>
                              Eski sipariş iptal edilecek, seçilen tedarikçi için yeni
                              satın alma siparişi canlı SQL'de Sipariş Verildi durumunda oluşturulacak. E-posta
                              gönderilmeyecek.
                            </p>
                          </div>
                          <div className="decision-confirmation__actions">
                            <button type="button" onClick={() => setConfirmation(false)}>
                              Vazgeç
                            </button>
                            <button
                              type="button"
                              onClick={() => resolveSupplierDelay("order_from_alternative")}
                            >
                              Onayla ve uygula
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                    {approvalError && (
                      <p className="approval-error">{approvalError}</p>
                    )}
                  </>
                ) : (
                  <div
                    className={`approval-result${
                      approval.status === "RejectedDelay"
                        ? " approval-result--rejected"
                        : ""
                    }`}
                  >
                    <Badge value={approval.status} />
                    <p>{translateUiText(agent.tool_result || alert.message)}</p>
                    {approval.replacement_purchase_order && (
                      <p>
                        Yeni PO: <strong>{approval.replacement_purchase_order.order_number}</strong>
                      </p>
                    )}
                    {approvalError && <p className="approval-error">{approvalError}</p>}
                  </div>
                )}
              </div>
            </SectionBlock>
          )}

          {priceApproval && (
            <SectionBlock
              eyebrow="Zorunlu İnsan Onayı · Fiyat Anomalisi"
              title={
                priceApprovalPending
                  ? "Fiyat artışı kararını ver"
                  : "Fiyat anomalisi kararı sonuçlandı"
              }
            >
              <div className="supplier-delay-approval price-approval">
                <div className="risk-summary">
                  <div>
                    <span>Mevcut birim fiyat</span>
                    <strong>{formatMoney(priceApproval.stored_unit_cost)}</strong>
                  </div>
                  <div>
                    <span>Önerilen birim fiyat</span>
                    <strong>{formatMoney(priceApproval.proposed_unit_cost)}</strong>
                  </div>
                  <div>
                    <span>Artış oranı</span>
                    <strong>%{Number(priceApproval.increase_percentage || 0).toLocaleString("tr-TR")}</strong>
                  </div>
                </div>

                {priceApproval.sender_verification_warning && (
                  <p className="approval-warning">
                    {translateUiText(priceApproval.sender_verification_warning)}
                  </p>
                )}

                <div className="inventory-impact inventory-impact--approval">
                  <p className="inventory-impact__title">Karar anındaki canlı stok</p>
                  {activity.current_inventory?.length ? (
                    activity.current_inventory.map((row) => (
                      <div className="inventory-impact__row" key={row.inventory_id}>
                        <div>
                          <strong>{row.product_name}</strong>
                          <span>{row.warehouse_name}</span>
                        </div>
                        <div className="stock-values">
                          <span>Eldeki <strong>{row.quantity_on_hand}</strong></span>
                          <span>Rezerve <strong>{row.reserved_quantity}</strong></span>
                          <span className={row.is_critical ? "is-critical" : ""}>
                            Kullanılabilir <strong>{row.available_quantity}</strong>
                          </span>
                        </div>
                      </div>
                    ))
                  ) : (
                    <p className="approval-warning">Bu ürün için canlı stok kaydı bulunamadı.</p>
                  )}
                </div>

                {priceApprovalPending ? (
                  <>
                    <p className="approval-explainer">
                      AI artışın olası nedenini analiz etti. Yalnızca yeni fiyatı
                      kabul edebilir veya fiyat artışını reddedebilirsin. Bu akışta
                      alternatif tedarikçi ve yeni PO seçeneği yoktur.
                    </p>
                    <div className="decision-grid">
                      <button
                        className="decision-button decision-button--secondary"
                        type="button"
                        disabled={Boolean(submittingChoice)}
                        onClick={() => resolvePriceAnomaly("accept_price")}
                      >
                        {submittingChoice === "accept_price"
                          ? "Uygulanıyor…"
                          : "1. Yeni fiyatı kabul et"}
                      </button>
                      <button
                        className="decision-button decision-button--danger"
                        type="button"
                        disabled={Boolean(submittingChoice)}
                        onClick={() => resolvePriceAnomaly("reject_price")}
                      >
                        {submittingChoice === "reject_price"
                          ? "Reddediliyor…"
                          : "2. Fiyat artışını reddet"}
                      </button>
                    </div>
                    {approvalError && <p className="approval-error">{approvalError}</p>}
                  </>
                ) : (
                  <div
                    className={`approval-result${
                      priceApproval.status === "RejectedPrice"
                        ? " approval-result--rejected"
                        : ""
                    }`}
                  >
                    <Badge value={priceApproval.status} />
                    <p>{translateUiText(agent.tool_result || alert.message)}</p>
                  </div>
                )}
              </div>
            </SectionBlock>
          )}
        </div>
      )}
    </article>
  );
}

function ControlTower({ user, onLogout }) {
  const [activeView, setActiveView] = useState("overview");
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [toast, setToast] = useState(null);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [selectedMail, setSelectedMail] = useState(null);
  const [reprocessingMail, setReprocessingMail] = useState(false);
  const [mailActionError, setMailActionError] = useState("");
  const [readAlertIds, setReadAlertIds] = useState(() => {
    try {
      return JSON.parse(window.localStorage.getItem("erpilot-read-alerts") || "[]");
    } catch {
      return [];
    }
  });
  const latestAlertId = useRef(0);
  const initialized = useRef(false);

  const loadLiveData = useCallback(async ({ manual = false } = {}) => {
    if (manual) setRefreshing(true);
    try {
      const response = await apiFetch(
        `${API_BASE_URL}/operations/overview?limit=150`,
        { headers: { Accept: "application/json" } },
      );
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      let nextPayload = await response.json();
      if (!nextPayload?.success) {
        throw new Error("Geçersiz canlı veri yanıtı");
      }

      try {
        const inventoryResponse = await apiFetch(`${API_BASE_URL}/inventory`, {
          headers: { Accept: "application/json" },
        });
        if (inventoryResponse.ok) {
          const inventoryPayload = await inventoryResponse.json();
          if (inventoryPayload?.success && Array.isArray(inventoryPayload.data)) {
            nextPayload = {
              ...nextPayload,
              inventory: inventoryPayload.data,
            };
          }
        }
      } catch (inventoryRequestError) {
        console.warn(
          "Ayrı stok sorgusu yanıt vermedi; operasyon özetindeki stok verisi kullanılıyor.",
          inventoryRequestError,
        );
      }

      const newestActivity = nextPayload.activities?.[0];
      const newestId = Number(newestActivity?.alert?.alert_id || 0);
      if (
        initialized.current &&
        newestActivity &&
        newestId > latestAlertId.current
      ) {
        setToast(newestActivity);
      }
      initialized.current = true;
      latestAlertId.current = Math.max(latestAlertId.current, newestId);
      setPayload(nextPayload);
      setError("");
    } catch (requestError) {
      console.error(requestError);
      setPayload(null);
      setError(
        "Sunucu veya SQL bağlantısına ulaşılamıyor. Uydurma veri gösterilmedi.",
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadLiveData();
    const intervalId = window.setInterval(() => loadLiveData(), 7000);
    return () => window.clearInterval(intervalId);
  }, [loadLiveData]);

  useEffect(() => {
    if (!toast) return undefined;
    const timerId = window.setTimeout(() => setToast(null), 9000);
    return () => window.clearTimeout(timerId);
  }, [toast]);

  useEffect(() => {
    setSearch("");
    setNotificationsOpen(false);
  }, [activeView]);

  const activities = useMemo(
    () => payload?.activities || [],
    [payload],
  );
  const messages = useMemo(
    () => payload?.messages || [],
    [payload],
  );
  const inventory = useMemo(
    () =>
      (Array.isArray(payload?.inventory) ? payload.inventory : []).map(
        (row) => {
          const quantityOnHand = Number(row.quantity_on_hand ?? 0);
          const reservedQuantity = Number(row.reserved_quantity ?? 0);
          const availableQuantity = Number(
            row.available_quantity ?? quantityOnHand - reservedQuantity,
          );
          return {
            ...row,
            product_name: row.product_name || `Ürün #${row.product_id}`,
            warehouse_name:
              row.warehouse_name || `Depo #${row.warehouse_id}`,
            quantity_on_hand: quantityOnHand,
            reserved_quantity: reservedQuantity,
            available_quantity: availableQuantity,
            is_critical:
              row.is_critical ??
              availableQuantity <= Number(payload?.metrics?.critical_stock_threshold ?? 10),
          };
        },
      ),
    [payload],
  );
  const purchaseOrders = useMemo(
    () => payload?.purchase_orders || [],
    [payload],
  );
  const metrics = payload?.metrics || {};
  const approvals = useMemo(() => payload?.approvals || [], [payload]);
  const approvalActivities = useMemo(
    () =>
      activities.filter(
        (row) =>
          row.supplier_delay_approval ||
          row.price_anomaly_approval ||
          row.demand_spike_approval,
      ),
    [activities],
  );
  const pendingApprovals = useMemo(
    () =>
      approvalActivities.filter(
        (row) =>
          row.supplier_delay_approval?.status === "Pending" ||
          row.price_anomaly_approval?.status === "Pending" ||
          row.demand_spike_approval?.status === "Pending",
      ),
    [approvalActivities],
  );
  const resolvedApprovals = useMemo(
    () => approvalActivities.filter((row) => !pendingApprovals.includes(row)),
    [approvalActivities, pendingApprovals],
  );
  const supplierDelayActivities = useMemo(
    () => activities.filter((row) => row.agent?.scenario_name === "SupplierDelay"),
    [activities],
  );
  const demandSpikeActivities = useMemo(
    () => activities.filter((row) => row.agent?.scenario_name === "DemandSpike"),
    [activities],
  );
  const priceAnomalyActivities = useMemo(
    () => activities.filter((row) => row.agent?.scenario_name === "PriceAnomaly"),
    [activities],
  );
  const unreadActivities = useMemo(
    () => activities.filter((row) => !readAlertIds.includes(row.alert.alert_id)),
    [activities, readAlertIds],
  );
  const selectedMailActivity = useMemo(
    () =>
      selectedMail
        ? activities.find(
            (row) =>
              row.mail?.supplier_message_id === selectedMail.supplier_message_id,
          )
        : null,
    [activities, selectedMail],
  );

  function markAlertsRead(ids = activities.map((row) => row.alert.alert_id)) {
    const next = Array.from(new Set([...readAlertIds, ...ids])).slice(-500);
    setReadAlertIds(next);
    window.localStorage.setItem("erpilot-read-alerts", JSON.stringify(next));
  }

  async function reprocessSelectedMail() {
    if (!selectedMail) return;
    setReprocessingMail(true);
    setMailActionError("");
    try {
      const response = await apiFetch(
        `${API_BASE_URL}/operations/messages/${selectedMail.supplier_message_id}/reprocess`,
        { method: "POST", headers: { Accept: "application/json" } },
      );
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
      setSelectedMail(body.message);
      await loadLiveData({ manual: true });
      setActiveView("approvals");
    } catch (requestError) {
      setMailActionError(
        translateUiText(requestError.message) || "Mail yeniden işlenemedi.",
      );
    } finally {
      setReprocessingMail(false);
    }
  }

  const normalizedSearch = normalizeSearchText(search);
  const matches = useCallback(
    (parts) => {
      if (!normalizedSearch) return true;
      const searchableText = normalizeSearchText(parts.filter(Boolean).join(" "));
      return normalizedSearch
        .split(/\s+/)
        .every((token) => searchableText.includes(token));
    },
    [normalizedSearch],
  );

  const filteredActivities = useMemo(
    () =>
      activities.filter((row) =>
        matches([
          row.alert?.title,
          row.alert?.message,
          row.agent?.scenario_name,
          row.agent?.decision,
          row.agent?.tool_result,
          row.mail?.subject,
          row.mail?.sender_email,
          row.mail?.summary,
          row.order?.order_number,
          row.order?.product_name,
          row.order?.supplier_name,
        ]),
      ),
    [activities, matches],
  );

  const filteredMessages = useMemo(
    () =>
      messages.filter((row) =>
        matches([
          row.subject,
          row.sender_email,
          row.summary,
          row.purchase_order_number,
          row.event_type,
          row.processing_status,
        ]),
      ),
    [messages, matches],
  );

  const filteredInventory = useMemo(
    () =>
      inventory.filter((row) =>
        matches([
          row.inventory_id,
          row.product_id,
          row.sku,
          row.product_name,
          row.warehouse_id,
          row.warehouse_name,
          row.warehouse_city,
          row.warehouse_country,
          row.quantity_on_hand,
          row.reserved_quantity,
          row.available_quantity,
          row.is_critical ? "kritik" : "yeterli",
          "depo stok",
        ]),
      ),
    [inventory, matches],
  );

  const filteredPurchaseOrders = useMemo(
    () =>
      purchaseOrders.filter((row) =>
        matches([
          row.order_number,
          row.product_name,
          row.supplier_name,
          row.status,
          row.created_by,
        ]),
      ),
    [purchaseOrders, matches],
  );

  const scenarioPageTitles = {
    demand: "Talep Patlaması",
    delay: "Tedarikçi Gecikmesi",
    price: "Fiyat Anomalisi",
  };
  const currentPage =
    navigation.find((item) => item.id === activeView) || {
      ...navigation[0],
      label: scenarioPageTitles[activeView] || navigation[0].label,
    };

  function renderOverview() {
    const hasOperations = activities.length > 0;
    const hasPendingApproval = pendingApprovals.length > 0;
    const allApprovalsResolved =
      approvalActivities.length > 0 && !hasPendingApproval;
    const approvalSummary = (activity) => {
      const scenarioName = activity.agent?.scenario_name;
      const reference =
        activity.order?.order_number ||
        activity.order?.product_name ||
        `Aksiyon #${activity.alert?.alert_id}`;
      const descriptions = {
        SupplierDelay: `Alternatif tedarikçi veya gecikme kararı bekliyor · ${reference}`,
        DemandSpike: `Stok artırma ve tedarikçi seçimi bekliyor · ${reference}`,
        PriceAnomaly: `Yeni fiyat kararı bekliyor · ${reference}`,
      };
      return descriptions[scenarioName] || activity.alert?.message || reference;
    };
    const approvalTone = (activity) => {
      if (activity.agent?.scenario_name === "SupplierDelay") return "danger";
      if (activity.agent?.scenario_name === "DemandSpike") return "warning";
      return "accent";
    };

    return (
      <div className="control-tower">
        <section className="risk-summary-grid" aria-label="Senaryo özetleri">
          <button
            className="risk-summary-card risk-summary-card--warning"
            type="button"
            onClick={() => setActiveView("demand")}
          >
            <UiIcon name="trend" />
            <strong>{demandSpikeActivities.length}</strong>
            <span>Talep patlaması</span>
            <small>Canlı SQL sinyallerini incele →</small>
          </button>
          <button
            className="risk-summary-card risk-summary-card--danger"
            type="button"
            onClick={() => setActiveView("delay")}
          >
            <UiIcon name="truck" />
            <strong>{supplierDelayActivities.length}</strong>
            <span>Tedarikçi gecikmesi</span>
            <small>Gecikme kararlarını incele →</small>
          </button>
          <button
            className="risk-summary-card risk-summary-card--accent"
            type="button"
            onClick={() => setActiveView("price")}
          >
            <UiIcon name="tag" />
            <strong>{priceAnomalyActivities.length}</strong>
            <span>Fiyat anomalisi</span>
            <small>Fiyat değerlendirmelerini incele →</small>
          </button>
        </section>

        <section className="tower-section tower-section--approvals">
          <div className="tower-section__heading">
            <div>
              <p>İNSAN KONTROL NOKTASI</p>
              <h2>Bekleyen onaylar</h2>
            </div>
            <button type="button" onClick={() => setActiveView("approvals")}>
              Tümünü görüntüle <span>→</span>
            </button>
          </div>
          <div className="compact-approval-list">
            {pendingApprovals.length ? (
              pendingApprovals.slice(0, 4).map((activity) => (
                <article key={activity.alert.alert_id}>
                  <span className={`scenario-pill scenario-pill--${approvalTone(activity)}`}>
                    {labelFor(activity.agent?.scenario_name, scenarioLabels)}
                  </span>
                  <div>
                    <strong>{approvalSummary(activity)}</strong>
                    <small>{formatDate(activity.alert?.created_at)}</small>
                  </div>
                  <div className="compact-approval-list__actions">
                    <button type="button" onClick={() => setActiveView("approvals")}>
                      Detay
                    </button>
                    <button type="button" onClick={() => setActiveView("approvals")}>
                      Karar ver
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <div className="tower-empty-state">
                <span>✓</span>
                <div>
                  <strong>Bekleyen onay yok</strong>
                  <p>Tüm insan kontrol noktaları sonuçlandırıldı.</p>
                </div>
              </div>
            )}
          </div>
        </section>

        <section className="tower-section tower-section--timeline">
          <div className="tower-section__heading">
            <div>
              <p>CANLI OPERASYON AKIŞI</p>
              <h2>Çözüm zaman çizelgesi</h2>
            </div>
            <small>Son yenileme · {formatDate(payload?.generated_at)}</small>
          </div>
          <div className="resolution-timeline">
            <div className={hasOperations ? "is-complete" : "is-current"}>
              <span>{hasOperations ? "✓" : "1"}</span>
              <strong>Algılandı</strong>
            </div>
            <i className={hasOperations ? "is-complete" : ""} />
            <div className={hasOperations ? "is-complete" : "is-upcoming"}>
              <span>{hasOperations ? "✓" : "2"}</span>
              <strong>İncelendi</strong>
            </div>
            <i className={hasPendingApproval || allApprovalsResolved ? "is-complete" : ""} />
            <div className={hasPendingApproval ? "is-current" : allApprovalsResolved ? "is-complete" : "is-upcoming"}>
              <span>{allApprovalsResolved ? "✓" : "3"}</span>
              <strong>{hasPendingApproval ? "Onay bekliyor" : "Onay"}</strong>
            </div>
            <i className={allApprovalsResolved ? "is-complete" : ""} />
            <div className={allApprovalsResolved ? "is-complete" : "is-upcoming"}>
              <span>{allApprovalsResolved ? "✓" : "4"}</span>
              <strong>Çözüldü</strong>
            </div>
          </div>
        </section>

        <div className="metric-grid metric-grid--tower">
          <MetricCard
            label="Bugünkü aksiyon"
            value={metrics.actions_today ?? 0}
            note="Ajan Çalıştırmaları tablosu"
            tone="green"
            icon="action"
          />
          <MetricCard
            label="İşlenen mail"
            value={metrics.processed_emails_today ?? 0}
            note="Bugün başarıyla işlendi"
            tone="navy"
            icon="mail"
          />
          <MetricCard
            label="Bekleyen onay"
            value={metrics.pending_approvals ?? 0}
            note="Yetkili kararı gerekiyor"
            tone="amber"
            icon="approval"
          />
          <MetricCard
            label="Kritik stok"
            value={metrics.critical_stock_count ?? 0}
            note={`Eşik ≤ ${metrics.critical_stock_threshold ?? "—"}`}
            tone="red"
            icon="stock"
          />
        </div>

        <section className="overview-live-grid">
          <article className="page-panel overview-live-panel">
            <div className="panel-heading">
              <div>
                <p className="panel-heading__eyebrow">Canlı SQL · Stok</p>
                <h3>Kritik stoklar</h3>
                <p>Kullanılabilir miktarı eşik altında olan güncel depo kayıtları.</p>
              </div>
              <Badge
                value={inventory.some((row) => row.is_critical) ? "Critical" : "Completed"}
              />
            </div>
            <div className="overview-record-list">
              {inventory.filter((row) => row.is_critical).slice(0, 4).length ? (
                inventory.filter((row) => row.is_critical).slice(0, 4).map((row) => (
                  <button type="button" key={row.inventory_id} onClick={() => setActiveView("inventory")}>
                    <span>
                      <strong>{row.product_name}</strong>
                      <small>{row.sku} · {row.warehouse_name}</small>
                    </span>
                    <em>{row.available_quantity} kullanılabilir</em>
                  </button>
                ))
              ) : (
                <EmptyState title="Kritik stok yok">Canlı stok bakiyeleri tanımlı eşiklerin üzerinde.</EmptyState>
              )}
            </div>
          </article>

          <article className="page-panel overview-live-panel">
            <div className="panel-heading">
              <div>
                <p className="panel-heading__eyebrow">Ajan Uyarıları · Son hareketler</p>
                <h3>Yakın tarihli ajan aksiyonları</h3>
                <p>Karar ve SQL etkisiyle birlikte kaydedilen son operasyonlar.</p>
              </div>
              <span className="sql-proof">{activities.length} kayıt</span>
            </div>
            <div className="overview-record-list">
              {activities.slice(0, 4).length ? (
                activities.slice(0, 4).map((row) => (
                  <button type="button" key={row.alert.alert_id} onClick={() => setActiveView("actions")}>
                    <span>
                      <strong>{translateUiText(row.alert.title)}</strong>
                      <small>{labelFor(row.agent.scenario_name, scenarioLabels)} · {formatDate(row.alert.created_at)}</small>
                    </span>
                    <Badge value={row.alert.status} />
                  </button>
                ))
              ) : (
                <EmptyState title="Ajan aksiyonu yok">İlk canlı aksiyon oluştuğunda burada görünecek.</EmptyState>
              )}
            </div>
          </article>
        </section>
      </div>
    );
  }

  function renderScenario(scenarioName) {
    const config = {
      DemandSpike: {
        eyebrow: "10 DAKİKALIK CANLI SQL KONTROLÜ",
        title: "Talep Patlaması",
        description: "Kritik stok ve talep artışı tespitlerinden oluşan otomatik satın alma akışı.",
        rows: demandSpikeActivities,
      },
      PriceAnomaly: {
        eyebrow: "TEDARİKÇİ FİYAT MAİLLERİ",
        title: "Fiyat Anomalisi",
        description: "Birim fiyat artışı, olası neden analizi ve insan kararının tek çalışma alanı.",
        rows: priceAnomalyActivities,
      },
      SupplierDelay: {
        eyebrow: "TEDARİKÇİ GECİKME MAİLLERİ",
        title: "Tedarikçi Gecikmesi",
        description: "Gecikme bildirimi, aktif alternatif önerisi ve onay sonrası yeni PO akışı.",
        rows: supplierDelayActivities,
      },
    }[scenarioName];
    const pendingCount = config.rows.filter(
      (row) =>
        row.supplier_delay_approval?.status === "Pending" ||
        row.price_anomaly_approval?.status === "Pending" ||
        row.demand_spike_approval?.status === "Pending",
    ).length;
    return (
      <div className={`scenario-workspace scenario-workspace--${scenarioName}`}>
        <section className="scenario-workspace__header">
          <div>
            <span>{config.eyebrow}</span>
            <h2>{config.title}</h2>
            <p>{config.description}</p>
          </div>
          <div className="scenario-workspace__stats">
            <span><strong>{config.rows.length}</strong><small>toplam olay</small></span>
            <span><strong>{pendingCount}</strong><small>karar bekliyor</small></span>
          </div>
        </section>
        <section className="page-panel">
          <div className="panel-heading">
            <div>
              <p className="panel-heading__eyebrow">Canlı senaryo kayıtları</p>
              <h3>{config.title} olayları</h3>
              <p>Her kart mail veya SQL kaynağını, kararı ve kalıcı SQL etkisini gösterir.</p>
            </div>
            <Badge value={pendingCount ? "PendingApproval" : "Completed"} />
          </div>
          <div className="activity-list">
            {config.rows.length ? config.rows.map((activity, index) => (
              <ActivityCard
                key={activity.alert.alert_id}
                activity={activity}
                defaultOpen={index === 0}
                onResolved={() => loadLiveData({ manual: true })}
              />
            )) : (
              <EmptyState title={`${config.title} kaydı yok`}>
                Canlı veri kaynağında bu senaryoya ait bir olay oluştuğunda burada görünecek.
              </EmptyState>
            )}
          </div>
        </section>
      </div>
    );
  }

  function renderActions() {
    return (
      <section className="page-panel">
        <div className="panel-heading panel-heading--with-search">
          <div>
            <p className="panel-heading__eyebrow">Gerçek Ajan Uyarıları kayıtları</p>
            <h3>Alınan aksiyonlar</h3>
            <p>Her kart canlı sunucu ve SQL kayıtlarından oluşturulur.</p>
          </div>
          <input
            className="search-input"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="PO, mail, ürün veya aksiyon ara"
          />
        </div>
        <div className="activity-list">
          {filteredActivities.length ? (
            filteredActivities.map((activity) => (
              <ActivityCard
                key={activity.alert.alert_id}
                activity={activity}
                onResolved={() => loadLiveData({ manual: true })}
              />
            ))
          ) : (
            <EmptyState title="Aksiyon bulunamadı">
              SQL'de kayıt yok veya arama kriteri eşleşmedi.
            </EmptyState>
          )}
        </div>
      </section>
    );
  }

  function renderApprovals() {
    return (
      <div className="approval-center">
        <section className="approval-summary">
          <div>
            <span className="approval-summary__eyebrow">İNSAN KONTROL NOKTASI</span>
            <h2>Karar kuyruğu</h2>
            <p>Talep Patlaması, Fiyat Anomalisi ve Tedarikçi Gecikmesi kararları aynı canlı SQL kuyruğunda yönetilir.</p>
          </div>
          <div className="approval-summary__numbers">
            <span><strong>{pendingApprovals.length}</strong><small>bekleyen</small></span>
            <span><strong>{resolvedApprovals.length}</strong><small>sonuçlanan</small></span>
          </div>
        </section>

        <section className="page-panel">
          <div className="panel-heading">
            <div>
              <p className="panel-heading__eyebrow">Öncelikli kuyruk</p>
              <h3>Onay bekleyenler</h3>
              <p>Bu kayıtlar karar verilene kadar ERPilot tarafından otomatik kapatılmaz.</p>
            </div>
            <Badge value={pendingApprovals.length ? "PendingApproval" : "Completed"} />
          </div>
          <div className="activity-list">
            {pendingApprovals.length ? pendingApprovals.map((activity) => (
              <ActivityCard key={activity.alert.alert_id} activity={activity} defaultOpen onResolved={() => loadLiveData({ manual: true })} />
            )) : (
              <EmptyState title="Bekleyen onay yok">Tüm kararlar sonuçlandı. Yeni bir insan onayı gerektiğinde burada görünecek.</EmptyState>
            )}
          </div>
        </section>

        {resolvedApprovals.length > 0 && (
          <section className="page-panel">
            <div className="panel-heading">
              <div>
                <p className="panel-heading__eyebrow">Karar geçmişi</p>
                <h3>Sonuçlanan onaylar</h3>
                <p>Onay sonrası karar ve canlı SQL etkisi burada kalıcıdır.</p>
              </div>
              <Badge value="Completed" />
            </div>
            <div className="activity-list">
              {resolvedApprovals.map((activity) => (
                <ActivityCard key={activity.alert.alert_id} activity={activity} onResolved={() => loadLiveData({ manual: true })} />
              ))}
            </div>
          </section>
        )}

        <section className="page-panel approval-register">
          <div className="panel-heading">
            <div>
              <p className="panel-heading__eyebrow">Onay Talepleri tablosu</p>
              <h3>Tüm onay kayıtları</h3>
              <p>Üç operasyon senaryosunda SQL'e düşen her onay burada eksiksiz listelenir.</p>
            </div>
            <span className="sql-proof">{approvals.length} SQL kaydı</span>
          </div>
          {approvals.length ? (
            <div className="approval-register__list">
              {approvals.map((approvalRow) => (
                <article key={approvalRow.approval_request_id}>
                  <span className="approval-register__scenario">
                    {labelFor(approvalRow.scenario_name, scenarioLabels)}
                  </span>
                  <div>
                    <strong>{labelFor(approvalRow.action_name, actionLabels)}</strong>
                    <p>{translateUiText(approvalRow.reason)}</p>
                    <small>
                      #{approvalRow.approval_request_id} · {approvalRow.source_reference || "Kaynak yok"} ·{" "}
                      {formatDate(approvalRow.created_at)}
                    </small>
                  </div>
                  <Badge value={approvalRow.status} />
                </article>
              ))}
            </div>
          ) : (
            <EmptyState title="Onay kaydı yok">Onay Talepleri tablosu henüz boş.</EmptyState>
          )}
        </section>
      </div>
    );
  }

  function renderMail() {
    const mailService = payload?.services?.mail_listener;
    const mailServiceRunning = mailService?.status === "Running";
    return (
      <section className="page-panel">
        <div className="panel-heading panel-heading--with-search">
          <div>
            <p className="panel-heading__eyebrow">Tedarikçi Mesajları tablosu</p>
            <h3>Gelen tedarikçi mailleri</h3>
            <p>Mail özeti, doğrulama sonucu ve bağlı sipariş birlikte görünür.</p>
          </div>
          <input
            className="search-input"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Konu, gönderen veya PO ara"
          />
        </div>
        <div
          className={`service-strip${
            mailServiceRunning ? "" : " service-strip--warning"
          }`}
        >
          <span />
          <div>
            <strong>
              {mailServiceRunning
                ? "Mail izleyici çalışıyor"
                : "Mail izleyici yapılandırılmadı"}
            </strong>
            <small>
              {mailServiceRunning
                ? `Gelen kutusu ${mailService.poll_seconds} saniyede bir kontrol ediliyor.`
                : "E-posta adresi ve e-posta parolası tanımlanmadan yeni mailler otomatik işlenemez."}
            </small>
          </div>
        </div>
        {filteredMessages.length ? (
          <div className="mail-list">
            {filteredMessages.map((mail) => (
              <button
                className="mail-row"
                type="button"
                key={mail.supplier_message_id}
                onClick={() => {
                  setSelectedMail(mail);
                  setMailActionError("");
                }}
              >
                <span className="mail-row__icon">✉</span>
                <span className="mail-row__content">
                  <span className="mail-row__topline">
                    <strong>{mail.subject}</strong>
                    <Badge value={mail.processing_status} />
                  </span>
                  <span className="mail-row__sender">
                    {mail.sender_email || "Gönderen bulunamadı"} ·{" "}
                    {formatDate(mail.received_at)}
                  </span>
                  <span className="mail-row__summary">{translateUiText(mail.summary)}</span>
                  <span className="mail-row__meta">
                    {mail.purchase_order_number || "PO bulunamadı"}
                    <i />
                    {mail.sender_verified
                      ? "Gönderen doğrulandı"
                      : "Gönderen doğrulanmadı"}
                  </span>
                </span>
                <span className="mail-row__arrow">→</span>
              </button>
            ))}
          </div>
        ) : (
          <EmptyState title="Mail kaydı bulunamadı">
            Tedarikçi Mesajları tablosunda kayıt yok veya arama eşleşmedi.
          </EmptyState>
        )}
      </section>
    );
  }

  function renderInventory() {
    return (
      <section className="page-panel page-panel--table">
        <div className="panel-heading panel-heading--with-search">
          <div>
            <p className="panel-heading__eyebrow">Stok tablosu</p>
            <h3>Güncel stok durumu</h3>
            <p>Gösterilen bütün bakiyeler canlı SQL kaydıdır.</p>
          </div>
          <div className="inventory-search-tools">
            <span className="sql-proof">
              {filteredInventory.length} / {inventory.length} kayıt
            </span>
            <input
              className="search-input"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="SKU, ürün, şehir veya depo ara"
            />
          </div>
        </div>
        {filteredInventory.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>SKU / Ürün</th>
                  <th>Depo</th>
                  <th>Eldeki</th>
                  <th>Rezerve</th>
                  <th>Kullanılabilir</th>
                  <th>Durum</th>
                  <th>Son güncelleme</th>
                </tr>
              </thead>
              <tbody>
                {filteredInventory.map((row) => (
                  <tr key={row.inventory_id}>
                    <td>
                      <strong>{row.product_name}</strong>
                      <span className="table-subline">{row.sku}</span>
                    </td>
                    <td>
                      <strong>{row.warehouse_name}</strong>
                      {(row.warehouse_city || row.warehouse_country) && (
                        <span className="table-subline">
                          {[row.warehouse_city, row.warehouse_country]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      )}
                    </td>
                    <td>{row.quantity_on_hand}</td>
                    <td>{row.reserved_quantity}</td>
                    <td className="table-strong">{row.available_quantity}</td>
                    <td>
                      <Badge
                        value={row.is_critical ? "Kritik" : "Yeterli"}
                        tone={row.is_critical ? "danger" : "success"}
                      />
                    </td>
                    <td>{formatDate(row.last_updated)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title={inventory.length ? "Aramayla eşleşen stok yok" : "Stok kaydı bulunamadı"}>
            {inventory.length ? (
              <>
                Arama ölçütünü değiştir veya{" "}
                <button
                  className="empty-state__reset"
                  type="button"
                  onClick={() => setSearch("")}
                >
                  aramayı temizle
                </button>
                .
              </>
            ) : (
              "Canlı SQL stok tablosunda gösterilebilir kayıt bulunamadı."
            )}
          </EmptyState>
        )}
      </section>
    );
  }

  function renderPurchaseOrders() {
    return (
      <section className="page-panel page-panel--table">
        <div className="panel-heading panel-heading--with-search">
          <div>
            <p className="panel-heading__eyebrow">Satın Alma Siparişleri tablosu</p>
            <h3>Satın alma siparişleri</h3>
            <p>Bilinen eski demo kayıtları API seviyesinde dışarıda bırakılır.</p>
          </div>
          <input
            className="search-input"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="PO, ürün veya tedarikçi ara"
          />
        </div>
        {filteredPurchaseOrders.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Sipariş</th>
                  <th>Ürün / Tedarikçi</th>
                  <th>Miktar</th>
                  <th>Toplam</th>
                  <th>Durum</th>
                  <th>Beklenen teslimat</th>
                  <th>Oluşturan</th>
                </tr>
              </thead>
              <tbody>
                {filteredPurchaseOrders.map((row) => (
                  <tr key={row.purchase_order_id}>
                    <td>
                      <strong className="mono">{row.order_number}</strong>
                      <span className="table-subline">Kimlik #{row.purchase_order_id}</span>
                    </td>
                    <td>
                      <strong>{row.product_name}</strong>
                      <span className="table-subline">{row.supplier_name}</span>
                    </td>
                    <td>{row.quantity}</td>
                    <td className="table-strong">{formatMoney(row.total_amount)}</td>
                    <td><Badge value={row.status} /></td>
                    <td>{formatDate(row.expected_delivery_date, false)}</td>
                    <td>{row.created_by || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="Satın alma kaydı bulunamadı">
            Satın Alma Siparişleri tablosunda gösterilebilir kayıt yok.
          </EmptyState>
        )}
      </section>
    );
  }

  function renderPage() {
    if (activeView === "demand") return renderScenario("DemandSpike");
    if (activeView === "price") return renderScenario("PriceAnomaly");
    if (activeView === "delay") return renderScenario("SupplierDelay");
    if (activeView === "approvals") return renderApprovals();
    if (activeView === "actions") return renderActions();
    if (activeView === "mail") return renderMail();
    if (activeView === "inventory") return renderInventory();
    if (activeView === "orders") return renderPurchaseOrders();
    return renderOverview();
  }

  return (
    <div className="app-shell">
      {toast && (
        <aside className="action-toast" role="status">
          <span className="action-toast__icon">✓</span>
          <div>
            <p>Yeni ajan aksiyonu</p>
            <strong>{translateUiText(toast.alert.title)}</strong>
            <span>{translateUiText(toast.alert.message)}</span>
          </div>
          <button type="button" onClick={() => setToast(null)} aria-label="Kapat">
            ×
          </button>
        </aside>
      )}

      <aside className="sidebar">
        <div className="brand">
          <span className="brand__mark">EP</span>
          <div>
            <strong>ERPilot</strong>
            <span>Operasyon Merkezi</span>
          </div>
        </div>
        <nav className="sidebar__nav" aria-label="Ana menü">
          {navigation.map((item, index) => (
            <div className="sidebar__nav-item" key={item.id}>
              {(index === 0 || navigation[index - 1].section !== item.section) && (
                <p>{item.section}</p>
              )}
              <button
                type="button"
                className={activeView === item.id ? "is-active" : ""}
                onClick={() => setActiveView(item.id)}
              >
                <span>{item.icon}</span>
                {item.label}
                {item.id === "actions" && activities.length > 0 && <small>{activities.length}</small>}
                {item.id === "approvals" && pendingApprovals.length > 0 && <small>{pendingApprovals.length}</small>}
              </button>
            </div>
          ))}
        </nav>
        <div className={`connection-card${error ? " is-offline" : ""}`}>
          <span className="connection-card__dot" />
          <div>
            <strong>{error ? "Bağlantı yok" : "SQL bağlantısı canlı"}</strong>
            <span>
              {error
                ? "Sunucu kontrol edilmeli"
                : `${payload?.database?.dialect || "sql"} · 7 sn yenileme`}
            </span>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <p>ERPilot · Canlı SQL Operasyon Merkezi</p>
            <h1>{currentPage.label}</h1>
          </div>
          <div className="topbar__actions">
            <div className={`live-chip${error ? " is-offline" : ""}`}>
              <span />
              {error ? "Sunucu çevrimdışı" : "Canlı bağlantı"}
            </div>
            <button
              className="icon-button"
              type="button"
              aria-label="Bildirimler"
              onClick={() => {
                const willOpen = !notificationsOpen;
                setNotificationsOpen(willOpen);
                if (willOpen) markAlertsRead();
              }}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" />
              </svg>
              {unreadActivities.length > 0 && <span>{Math.min(unreadActivities.length, 99)}</span>}
            </button>
            <button
              className="refresh-button"
              type="button"
              disabled={refreshing}
              onClick={() => loadLiveData({ manual: true })}
            >
              {refreshing ? "Yenileniyor…" : "Veriyi yenile"}
            </button>
            <div className="user-menu">
              <span className="user-menu__avatar">EA</span>
              <span className="user-menu__identity">
                <strong>{user?.display_name || "ERPilot Yöneticisi"}</strong>
                <small>{user?.username || "admin@example.com"}</small>
              </span>
              <button type="button" onClick={onLogout}>
                Çıkış
              </button>
            </div>
          </div>

          {notificationsOpen && (
            <aside className="notification-panel">
              <div className="notification-panel__header">
                <div>
                  <strong>Son bildirimler</strong>
                  <span>Ajan Uyarıları tablosundan · açıldığında okundu sayılır</span>
                </div>
                <button type="button" onClick={() => setNotificationsOpen(false)}>
                  ×
                </button>
              </div>
              <div className="notification-panel__list">
                {activities.length ? (
                  activities.slice(0, 10).map((row) => (
                    <button
                      type="button"
                      key={row.alert.alert_id}
                      onClick={() => {
                        markAlertsRead([row.alert.alert_id]);
                        setActiveView(
                          row.supplier_delay_approval?.status === "Pending" ||
                            row.price_anomaly_approval?.status === "Pending" ||
                            row.demand_spike_approval?.status === "Pending"
                            ? "approvals"
                            : "actions",
                        );
                        setNotificationsOpen(false);
                      }}
                    >
                      <span className={`notice-dot notice-dot--${severityTone(row.alert.severity)}`} />
                      <span>
                        <strong>{translateUiText(row.alert.title)}</strong>
                        <small>{translateUiText(row.alert.message)}</small>
                        <em>{formatDate(row.alert.created_at)}</em>
                      </span>
                    </button>
                  ))
                ) : (
                  <p className="notification-panel__empty">Henüz bildirim yok.</p>
                )}
              </div>
            </aside>
          )}
        </header>

        <div className="mobile-nav">
          {navigation.map((item) => (
            <button
              key={item.id}
              type="button"
              className={activeView === item.id ? "is-active" : ""}
              onClick={() => setActiveView(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="page">
          {error && (
            <section className="connection-error">
              <div>
                <strong>Canlı veri gösterilemiyor</strong>
                <p>{error}</p>
              </div>
              <code>{API_BASE_URL || window.location.origin}</code>
            </section>
          )}

          {loading ? (
            <div className="loading-state">
              <span />
              <strong>Sunucu ve SQL kayıtları okunuyor…</strong>
            </div>
          ) : error ? (
            <EmptyState title="Veri yerine boş durum gösteriliyor">
              Bağlantı kurulana kadar ekranda örnek veya demo kayıt
              gösterilmeyecek.
            </EmptyState>
          ) : (
            renderPage()
          )}
        </div>
      </main>

      {selectedMail && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              setSelectedMail(null);
              setMailActionError("");
            }
          }}
        >
          <section className="mail-modal" role="dialog" aria-modal="true">
            <div className="mail-modal__header">
              <div>
                <p>Gelen mail #{selectedMail.supplier_message_id}</p>
                <h2>{selectedMail.subject}</h2>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedMail(null);
                  setMailActionError("");
                }}
                aria-label="Mail ayrıntısını kapat"
              >
                ×
              </button>
            </div>
            <div className="mail-modal__meta">
              <span><b>Kimden:</b> {selectedMail.sender_email || "—"}</span>
              <span><b>PO:</b> {selectedMail.purchase_order_number || "—"}</span>
              <span><b>Alındı:</b> {formatDate(selectedMail.received_at)}</span>
              <Badge value={selectedMail.processing_status} />
            </div>
            <SectionBlock eyebrow="Mailin Ana Fikri">
              <p>{translateUiText(selectedMail.summary)}</p>
            </SectionBlock>
            {selectedMail.event_type === "SupplierPriceIncrease" && (
              <div className="ai-insight ai-insight--mail">
                <span className="ai-insight__icon">AI</span>
                <div>
                  <p>AI INSIGHT · FİYAT ARTIŞININ OLASI NEDENİ</p>
                  <strong>
                    {translateUiText(selectedMail.price_cause_insight) ||
                      translateUiText(selectedMailActivity?.mail?.price_cause_insight) ||
                      "Maildeki veriler neden analizi için yeterli değil."}
                  </strong>
                </div>
              </div>
            )}
            <SectionBlock eyebrow="Gerçek Mail İçeriği" muted>
              <pre>{selectedMail.body_text || "Mail gövdesi bulunmuyor."}</pre>
            </SectionBlock>
            {selectedMail.error_message && (
              <div className="mail-error">
                <strong>İşleme notu</strong>
                <p>{translateUiText(selectedMail.error_message)}</p>
              </div>
            )}
            {["Rejected", "Failed"].includes(selectedMail.processing_status) && (
              <div className="mail-reprocess">
                <div>
                  <strong>Bu kayıt eski akışta otomatik kapanmış olabilir</strong>
                  <p>
                    Maili yeniden göndermeden güncel kurallarla insan onayına alabilirsin.
                  </p>
                </div>
                <button
                  className="decision-button decision-button--primary"
                  type="button"
                  disabled={reprocessingMail}
                  onClick={reprocessSelectedMail}
                >
                  {reprocessingMail ? "Yeniden işleniyor…" : "Yeniden işle ve onaya gönder"}
                </button>
              </div>
            )}
            {mailActionError && <p className="approval-error">{mailActionError}</p>}
          </section>
        </div>
      )}
    </div>
  );
}

function LoginScreen({ onAuthenticated }) {
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [loginError, setLoginError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitting(true);
    setLoginError("");
    try {
      const response = await apiFetch(`${API_BASE_URL}/auth/login`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          username: "admin@example.com",
          password,
        }),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok || !body.success) {
        throw new Error(body.detail || "Giriş yapılamadı.");
      }
      setPassword("");
      onAuthenticated(body.user);
    } catch (requestError) {
      setLoginError(requestError.message || "Sunucuya ulaşılamadı.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-page">
      <div className="login-page__glow login-page__glow--one" />
      <div className="login-page__glow login-page__glow--two" />
      <section className="login-showcase" aria-label="ERPilot tanıtımı">
        <div className="login-brand">
          <span>EP</span>
          <div>
            <strong>ERPilot</strong>
            <small>Birleşik Operasyon Merkezi</small>
          </div>
        </div>
        <div className="login-showcase__copy">
          <p>AKILLI ERP KONTROL KULESİ</p>
          <h1>Operasyonun nabzı.<br />Tek ekranda, gerçek zamanda.</h1>
          <span>
            Canlı SQL kayıtları, insan onaylı ajan kararları ve tedarik
            süreçleri güvenli bir çalışma alanında buluşur.
          </span>
        </div>
        <div className="login-capabilities">
          <article>
            <b>01</b>
            <div><strong>Canlı SQL</strong><span>Gerçek operasyon verisi</span></div>
          </article>
          <article>
            <b>02</b>
            <div><strong>İnsan Onayı</strong><span>Kontrollü ajan aksiyonları</span></div>
          </article>
          <article>
            <b>03</b>
            <div><strong>AI Insight</strong><span>Karar destek görünümü</span></div>
          </article>
        </div>
        <p className="login-showcase__footer">ERPilot · Sürüm 4.12</p>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <div className="login-card__header">
            <span className="login-card__security">GÜVENLİ OTURUM</span>
            <h2>Tekrar hoş geldiniz</h2>
            <p>Operasyon merkezine devam etmek için hesabınızla giriş yapın.</p>
          </div>
          <form onSubmit={handleSubmit}>
            <label htmlFor="login-email">Şirket e-postası</label>
            <div className="login-input login-input--locked">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M4 6h16v12H4zM4 7l8 6 8-6" />
              </svg>
              <input
                id="login-email"
                type="email"
                value="admin@example.com"
                readOnly
                autoComplete="username"
              />
              <span>✓</span>
            </div>

            <label htmlFor="login-password">Parola</label>
            <div className="login-input">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M7 10V8a5 5 0 0 1 10 0v2M5 10h14v10H5z" />
              </svg>
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Parolanızı girin"
                autoComplete="current-password"
                autoFocus
                required
              />
              <button
                type="button"
                className="login-input__toggle"
                onClick={() => setShowPassword((value) => !value)}
                aria-label={showPassword ? "Parolayı gizle" : "Parolayı göster"}
              >
                {showPassword ? "Gizle" : "Göster"}
              </button>
            </div>

            {loginError && (
              <p className="login-card__error" role="alert">{loginError}</p>
            )}

            <button
              type="submit"
              className="login-submit"
              disabled={submitting || !password}
            >
              {submitting ? "Doğrulanıyor…" : "Operasyon merkezine gir"}
              {!submitting && <span>→</span>}
            </button>
          </form>
          <div className="login-card__trust">
            <span>●</span>
            Oturumunuz güvenli, imzalı ve süre sınırlıdır.
          </div>
        </div>
      </section>
    </main>
  );
}

function App() {
  const [authState, setAuthState] = useState({
    checking: true,
    user: null,
  });

  const checkSession = useCallback(async () => {
    try {
      const response = await apiFetch(`${API_BASE_URL}/auth/session`, {
        headers: { Accept: "application/json" },
      });
      const body = await response.json().catch(() => ({}));
      setAuthState({
        checking: false,
        user: body.authenticated ? body.user : null,
      });
    } catch {
      setAuthState({ checking: false, user: null });
    }
  }, []);

  useEffect(() => {
    checkSession();
  }, [checkSession]);

  useEffect(() => {
    const handleUnauthorized = () => {
      setAuthState({ checking: false, user: null });
    };
    window.addEventListener("erpilot:unauthorized", handleUnauthorized);
    return () => {
      window.removeEventListener("erpilot:unauthorized", handleUnauthorized);
    };
  }, []);

  async function handleLogout() {
    try {
      await apiFetch(`${API_BASE_URL}/auth/logout`, { method: "POST" });
    } finally {
      setAuthState({ checking: false, user: null });
    }
  }

  if (authState.checking) {
    return (
      <main className="auth-splash">
        <span>EP</span>
        <strong>ERPilot hazırlanıyor</strong>
        <i />
      </main>
    );
  }

  if (!authState.user) {
    return (
      <LoginScreen
        onAuthenticated={(user) => setAuthState({ checking: false, user })}
      />
    );
  }

  return <ControlTower user={authState.user} onLogout={handleLogout} />;
}

export default App;
