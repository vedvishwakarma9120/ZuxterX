import React from "react";
import Avatar from "../common/Avatar";
import { COLORS, STUDY_NAV } from "../../config/constants";

export default function Sidebar({ active, navigateTo, user, handleLogout, showNotifs, setShowNotifs, notifCount, msgCount }) {

  return (
    <div className="sidebar-wrap" style={{ background: COLORS.surface, borderRight: `1px solid ${COLORS.border}`, display: "flex", flexDirection: "column", padding: "20px 12px", height: "100%", overflow: "hidden" }}>
      <div style={{ padding: "0 4px", marginBottom: 24 }}>
        <h2 className="brand-name" style={{ fontFamily: "StudyLines,'Syne',sans-serif", fontWeight: 800, fontSize: 22, letterSpacing: "-0.5px" }}>
          Zuxter<span style={{ color: COLORS.accent }}>X</span>
        </h2>
        <div style={{ fontSize: 11, color: COLORS.muted, marginTop: 2 }}>AI Study Platform</div>
      </div>

      <div onClick={() => navigateTo("profile")} title="Click to view profile"
        style={{ display: "flex", alignItems: "center", gap: 8, background: active === "profile" ? COLORS.accent + "12" : COLORS.surfaceAlt, borderRadius: 12, padding: "10px 12px", marginBottom: 28, border: `1px solid ${active === "profile" ? COLORS.accent + "44" : COLORS.border}`, cursor: "pointer", transition: "all .2s" }}>
        <Avatar src={user.avatar} name={user.name} size={36} />
        <div style={{ overflow: "hidden", flex: 1 }}>
          <div style={{ fontWeight: 600, fontSize: 13, fontFamily: "StudyLines,'Outfit',sans-serif", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{user.name}</div>
          <div style={{ fontSize: 10, color: COLORS.accent, marginTop: 1, fontWeight: 500 }}>
            ⭐ {user.xp || 0} XP · 🔥 {user.streak || 0} streak
          </div>
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 4, flex: 1, minHeight: 0, overflowY: "auto" }}>
        {STUDY_NAV.map(item => {
          const isActive = active === item.id;
          return (
            <button key={item.id} onClick={() => navigateTo(item.id)} className="nav-btn"
              style={{ padding: "8px 12px", border: "none", borderRadius: 8, cursor: "pointer", background: isActive ? COLORS.accentDim : "transparent", color: isActive ? COLORS.accent : COLORS.muted, fontFamily: "StudyLines,'Outfit',sans-serif", fontWeight: isActive ? 600 : 400, fontSize: 14, textAlign: "left", borderLeft: isActive ? `3px solid ${COLORS.accent}` : "3px solid transparent", display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ width: 20, textAlign: "center", fontSize: 16 }}>{item.icon}</span>{item.label}
            </button>
          );
        })}

        {/* Messages — navigates to messages page */}
        <button onClick={() => navigateTo("messages")} className="nav-btn"
          style={{ padding: "8px 12px", border: "none", borderRadius: 8, cursor: "pointer", background: active === "messages" ? COLORS.accentDim : "transparent", color: active === "messages" ? COLORS.accent : COLORS.muted, fontFamily: "StudyLines,'Outfit',sans-serif", fontWeight: active === "messages" ? 600 : 400, fontSize: 14, textAlign: "left", borderLeft: active === "messages" ? `3px solid ${COLORS.accent}` : "3px solid transparent", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}><span style={{ width: 20, textAlign: "center", fontSize: 16 }}>💬</span>Messages</div>
          {msgCount > 0 && <span style={{ background: COLORS.accent, color: "#000", borderRadius: "10px", padding: "1px 6px", fontSize: 10, fontWeight: 700 }}>{msgCount > 9 ? "9+" : msgCount}</span>}
        </button>

        {/* Notifications — toggles the notifications panel */}
        <button onClick={() => setShowNotifs(v => !v)} className="nav-btn notif-btn"
          style={{ padding: "8px 12px", border: "none", borderRadius: 8, cursor: "pointer", background: showNotifs ? COLORS.accentDim : "transparent", color: showNotifs ? COLORS.accent : COLORS.muted, fontFamily: "StudyLines,'Outfit',sans-serif", fontWeight: showNotifs ? 600 : 400, fontSize: 14, textAlign: "left", borderLeft: showNotifs ? `3px solid ${COLORS.accent}` : "3px solid transparent", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}><span style={{ width: 20, textAlign: "center", fontSize: 16 }}>🔔</span>Notifications</div>
          {notifCount > 0 && <span style={{ background: COLORS.pink, color: "#fff", borderRadius: "10px", padding: "1px 6px", fontSize: 10, fontWeight: 700 }}>{notifCount > 9 ? "9+" : notifCount}</span>}
        </button>
      </div>

      <button onClick={() => navigateTo("support")} className="nav-btn"
        style={{ padding: "8px 12px", border: `1px solid ${active === "support" ? COLORS.pink + "55" : COLORS.border}`, borderRadius: 8, cursor: "pointer", background: active === "support" ? COLORS.pink + "15" : "transparent", color: active === "support" ? COLORS.pink : COLORS.muted, fontFamily: "StudyLines,'Outfit',sans-serif", fontWeight: active === "support" ? 600 : 400, fontSize: 13, textAlign: "left", display: "flex", alignItems: "center", gap: 8, marginTop: 8, transition: "all 0.2s" }}>
        <span style={{ width: 20, textAlign: "center", fontSize: 16 }}>🎫</span> Support
      </button>

      <button onClick={handleLogout} style={{ marginTop: 8, padding: "8px 12px", border: `1px solid ${COLORS.danger}33`, borderRadius: 8, background: COLORS.danger + "12", color: COLORS.danger, cursor: "pointer", fontFamily: "StudyLines,'Outfit',sans-serif", fontWeight: 600, fontSize: 13, display: "flex", alignItems: "center", gap: 8, transition: "all 0.2s" }}
        onMouseOver={e => e.currentTarget.style.background = COLORS.danger + "25"} onMouseOut={e => e.currentTarget.style.background = COLORS.danger + "12"}>
        <span>⏻</span> Sign Out
      </button>
    </div>
  );
}
