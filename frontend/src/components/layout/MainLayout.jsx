import Sidebar from "./Sidebar";
import "../../styles/layout.css";

function MainLayout() {
  return (
    <div className="layout">
      <Sidebar />

      <main className="content">
        <h1>Gösterge Paneli</h1>
        <p>ERPilot Ajanına hoş geldiniz.</p>
      </main>
    </div>
  );
}

export default MainLayout;
