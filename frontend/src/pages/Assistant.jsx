import { useState } from "react";

function Assistant() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    {
      sender: "agent",
      text: "Merhaba, ben ERPilot Agent. ERP verileri ve alınan aksiyonlar hakkında soru sorabilirsin.",
    },
  ]);

  function handleSubmit(event) {
    event.preventDefault();

    if (!message.trim()) {
      return;
    }

    setMessages((currentMessages) => [
      ...currentMessages,
      {
        sender: "user",
        text: message,
      },
      {
        sender: "agent",
        text: "Bu ekran şu an frontend prototipidir. Bir sonraki adımda gerçek FastAPI ve ERP verilerine bağlanacaktır.",
      },
    ]);

    setMessage("");
  }

  return (
    <div className="flex h-[calc(100vh-96px)] flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-200 px-6 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 font-bold text-white">
            AI
          </div>

          <div>
            <h2 className="text-xl font-bold text-slate-900">
              ERPilot Yapay Zekâ Asistanı
            </h2>

            <p className="text-sm text-slate-500">
              Stok, tedarikçiler, siparişler ve ajan aksiyonları hakkında soru sorun.
            </p>
          </div>
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto bg-slate-50 p-6">
        {messages.map((item, index) => (
          <div
            key={`${item.sender}-${index}`}
            className={`flex ${
              item.sender === "user" ? "justify-end" : "justify-start"
            }`}
          >
            <div
              className={`max-w-xl rounded-2xl px-5 py-3 text-sm ${
                item.sender === "user"
                  ? "bg-blue-600 text-white"
                  : "border border-slate-200 bg-white text-slate-700"
              }`}
            >
              {item.text}
            </div>
          </div>
        ))}
      </div>

      <form
        onSubmit={handleSubmit}
        className="border-t border-slate-200 bg-white p-5"
      >
        <div className="flex gap-3">
          <input
            type="text"
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="Örneğin: Hangi ürünlerde stok riski var?"
            className="flex-1 rounded-xl border border-slate-300 px-4 py-3 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
          />

          <button
            type="submit"
            className="rounded-xl bg-blue-600 px-6 py-3 font-semibold text-white transition hover:bg-blue-700"
          >
            Gönder
          </button>
        </div>
      </form>
    </div>
  );
}

export default Assistant;
