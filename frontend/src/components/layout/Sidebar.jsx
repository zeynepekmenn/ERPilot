const menuItems = [
  "Gösterge Paneli",
  "Stok",
  "Satın Alma Siparişleri",
  "Tedarikçiler",
  "Karar Kayıtları",
  "Yapay Zekâ Asistanı",
  "Raporlar",
  "Ayarlar",
];

function Sidebar() {
  return (
    <aside className="w-72 shrink-0 bg-slate-950 px-6 py-7 text-white">
      <div className="border-b border-slate-800 pb-7">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-sm font-bold">
            EA
          </div>

          <div>
            <h1 className="text-lg font-bold">ERPilot Ajanı</h1>

            <p className="mt-1 text-xs text-slate-400">
              Otonom ERP Asistanı
            </p>
          </div>
        </div>
      </div>

      <nav className="mt-7">
        <ul className="space-y-2">
          {menuItems.map((item, index) => (
            <li key={item}>
              <button
                type="button"
                className={`w-full rounded-xl px-4 py-3 text-left text-sm font-medium transition ${
                  index === 0
                    ? "bg-blue-600 text-white"
                    : "text-slate-300 hover:bg-slate-900 hover:text-white"
                }`}
              >
                {item}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <div className="mt-8 rounded-2xl border border-slate-800 bg-slate-900 p-4">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />

          <span className="text-sm font-semibold text-emerald-400">
            Ajan Aktif
          </span>
        </div>

        <p className="mt-2 text-xs leading-5 text-slate-400">
          ERPilot Ajanı ERP verilerini izliyor ve iş risklerini değerlendiriyor.
        </p>
      </div>
    </aside>
  );
}

export default Sidebar;
