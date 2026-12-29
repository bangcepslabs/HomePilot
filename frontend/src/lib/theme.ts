import { create } from "zustand";

const defaultDashboardWidgets = ["metrics", "host", "events", "system"];
const savedDashboardWidgets = (() => {
  try {
    const parsed = JSON.parse(localStorage.getItem("homepilot-dashboard-widgets") ?? "null") as unknown;
    if (!Array.isArray(parsed)) return defaultDashboardWidgets;
    const valid = parsed.filter((item): item is string => typeof item === "string" && defaultDashboardWidgets.includes(item));
    return [...new Set(valid)];
  } catch {
    return defaultDashboardWidgets;
  }
})();
type ThemeState = { theme: "light" | "dark"; refreshSeconds: 15 | 30 | 60; chartRange: "1h" | "24h" | "7d" | "30d"; timezone: string; dashboardWidgets: string[]; dashboardDensity: "comfortable" | "compact"; setTheme: (theme: "light" | "dark") => void; toggle: () => void; setRefresh: (value: 15 | 30 | 60) => void; setChartRange: (value: ThemeState["chartRange"]) => void; setTimezone: (value: string) => void; setDashboardWidgets: (value: string[]) => void; setDashboardDensity: (value: ThemeState["dashboardDensity"]) => void; resetDashboardWidgets: () => void };
const validTimezones = ["Asia/Seoul", "UTC", "Asia/Tokyo", "America/Los_Angeles", "Europe/London"];
const savedTimezone = localStorage.getItem("homepilot-timezone");
export const useTheme = create<ThemeState>((set, get) => ({
  theme: localStorage.getItem("homepilot-theme") === "dark" ? "dark" : "light",
  refreshSeconds: [15, 30, 60].includes(Number(localStorage.getItem("homepilot-refresh"))) ? Number(localStorage.getItem("homepilot-refresh")) as 15 | 30 | 60 : 15,
  chartRange: (["1h", "24h", "7d", "30d"].includes(localStorage.getItem("homepilot-chart-range") ?? "") ? localStorage.getItem("homepilot-chart-range") : "24h") as ThemeState["chartRange"],
  timezone: validTimezones.includes(savedTimezone ?? "") ? savedTimezone! : "Asia/Seoul",
  dashboardWidgets: savedDashboardWidgets,
  dashboardDensity: localStorage.getItem("homepilot-dashboard-density") === "compact" ? "compact" : "comfortable",
  setTheme: (theme) => { localStorage.setItem("homepilot-theme", theme); document.documentElement.dataset.theme = theme; set({ theme }); },
  toggle: () => get().setTheme(get().theme === "light" ? "dark" : "light"),
  setRefresh: (refreshSeconds) => { localStorage.setItem("homepilot-refresh", String(refreshSeconds)); set({ refreshSeconds }); },
  setChartRange: (chartRange) => { localStorage.setItem("homepilot-chart-range", chartRange); set({ chartRange }); },
  setTimezone: (timezone) => { if (validTimezones.includes(timezone)) { localStorage.setItem("homepilot-timezone", timezone); set({ timezone }); } },
  setDashboardWidgets: (dashboardWidgets) => { const allowed = [...new Set(dashboardWidgets.filter((item) => defaultDashboardWidgets.includes(item)))]; localStorage.setItem("homepilot-dashboard-widgets", JSON.stringify(allowed)); set({ dashboardWidgets: allowed }); },
  setDashboardDensity: (dashboardDensity) => { localStorage.setItem("homepilot-dashboard-density", dashboardDensity); set({ dashboardDensity }); },
  resetDashboardWidgets: () => { localStorage.setItem("homepilot-dashboard-widgets", JSON.stringify(defaultDashboardWidgets)); set({ dashboardWidgets: defaultDashboardWidgets }); },
}));
