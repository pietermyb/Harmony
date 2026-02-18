import { NavLink, Outlet } from "react-router-dom";

const navItems = [
  { to: "/", label: "Search", icon: "🔍" },
  { to: "/vaults", label: "Vaults", icon: "🗄" },
  { to: "/documents", label: "Documents", icon: "📄" },
  { to: "/knowledge", label: "Knowledge", icon: "💡" },
  { to: "/indexing", label: "Indexing", icon: "⚙" },
];

export default function Layout() {
  return (
    <div className="flex h-screen bg-gray-50">
      <aside className="w-60 bg-gray-900 text-gray-100 flex flex-col">
        <div className="px-5 py-6 border-b border-gray-800">
          <h1 className="text-lg font-bold tracking-tight">Knowledge Vault</h1>
          <p className="text-xs text-gray-400 mt-0.5">RnD Platform</p>
        </div>
        <nav className="flex-1 py-4 space-y-1 px-3">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-indigo-600 text-white"
                    : "text-gray-300 hover:bg-gray-800 hover:text-white"
                }`
              }
            >
              <span className="text-base">{item.icon}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="px-3 pb-2">
          <NavLink
            to="/settings"
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? "bg-indigo-600 text-white"
                  : "text-gray-300 hover:bg-gray-800 hover:text-white"
              }`
            }
          >
            <span className="text-base">⚙️</span>
            Settings
          </NavLink>
        </div>
        <div className="px-5 py-4 border-t border-gray-800 text-xs text-gray-500">
          v0.1.0
        </div>
      </aside>

      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
