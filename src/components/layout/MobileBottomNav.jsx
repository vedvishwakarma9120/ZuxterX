import React from "react";
import { COLORS, STUDY_NAV } from "../../config/constants";

export default function MobileBottomNav({ active, setActive }) {
  return (
    <div className="mobile-bottomnav">
      {STUDY_NAV.map(item => {
        const isActive = active === item.id;
        return (
          <button key={item.id} aria-current={isActive ? "page" : undefined} onClick={() => setActive(item.id)}
            style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 2, background: "none", border: "none", cursor: "pointer", padding: "6px 0", color: isActive ? COLORS.accent : COLORS.muted }}>
            <span style={{ fontSize: 20 }}>{item.icon}</span>
            <span style={{ fontSize: 10, fontWeight: isActive ? 700 : 400, fontFamily: "StudyLines,'Outfit',sans-serif" }}>{item.mobileLabel}</span>
          </button>
        );
      })}
    </div>
  );
}
