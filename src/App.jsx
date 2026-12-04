import { loadAccount, recoveryLink, supabase } from "./utils/session";
import React, { useState, useEffect } from "react";
import { COLORS, ALL_BADGES, BASE_URL } from "./config/constants";
import { ThemeContext, applyTheme } from "./context/ThemeContext";
import { Spinner } from "./components/common/Spinner";
import { AuthScreen } from "./components/auth/AuthScreen";
import Sidebar from "./components/layout/Sidebar";
import MobileTopBar from "./components/layout/MobileTopBar";
import MobileBottomNav from "./components/layout/MobileBottomNav";
import NotificationsPanel from "./components/notifications/NotificationsPanel";
import ProfilePage from "./components/profile/ProfilePage";
import ZuxterConnect from "./components/connect/ZuxterConnect";
import SupportPage from "./components/support/SupportPage";
import MessagingPage from "./components/messaging/MessagingPage";
import { PlannerPage, QuestionsPage, SummaryPage } from "./components/ai/AIPages";
import BadgesPage from "./components/ai/BadgesPage";
import LeaderboardPage from "./components/ai/LeaderboardPage";
import AdminPanel from "./components/admin/AdminPanel";

function clearSession() {
  window._authToken = null;
  window._adminToken = null;
  localStorage.removeItem("zx_token");
  localStorage.removeItem("zx_admin_mode");
  localStorage.removeItem("zx_admin_token");
  sessionStorage.clear();
}

function getCss() {
  return `
    @keyframes fadeUp{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:none}}
    @keyframes badgePop{0%{transform:scale(0) rotate(-15deg)}70%{transform:scale(1.2) rotate(4deg)}100%{transform:scale(1) rotate(0deg)}}
    @keyframes pulse{0%,100%{opacity:1}50%{opacity:0.5}}
    @keyframes slideUp{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:none}}
    h1, h2, h3, h4, h5, h6 { color: ${COLORS.text} !important; }
    .nav-btn{transition:background-color 0.2s ease;}
    .nav-btn:hover{background:${COLORS.accent}18 !important;color:${COLORS.accent} !important}
    .post-card{transition:all 0.2s ease;}
    .post-card:hover{border-color:${COLORS.accent}44 !important;}
    .like-btn{transition:all 0.15s ease;}
    .like-btn:hover{transform:scale(1.1);}
    .connect-btn{transition:all 0.2s ease;}
    .connect-btn:hover{filter:brightness(1.15);}
    .mobile-topbar{display:none;position:fixed;top:0;left:0;right:0;z-index:200;background:${COLORS.surface};border-bottom:1px solid ${COLORS.border};padding:10px 16px;align-items:center;justify-content:space-between;height:56px}
    .mobile-bottomnav{display:none;position:fixed;bottom:0;left:0;right:0;z-index:200;background:${COLORS.surface};border-top:1px solid ${COLORS.border};padding:6px 0 10px;align-items:center;justify-content:space-around}
    @media(max-width:640px){
      .sidebar-wrap{display:none !important}
      .mobile-topbar{display:flex !important}
      .mobile-bottomnav{display:flex !important}
      .badge-toast{bottom:90px !important;right:12px !important;max-width:calc(100vw - 24px)}
      .connect-header{flex-direction:column !important;gap:8px !important}
    }
  `;
}

export default function App() {
  const [user, setUser] = useState(null);
  const [adminUser, setAdminUser] = useState(null);
  const [active, setActive] = useState("planner");
  const [prevActive, setPrevActive] = useState("planner");
  const [newBadge, setNewBadge] = useState(null);
  const [showNotifs, setShowNotifs] = useState(false);
  const [notifCount, setNotifCount] = useState(0);
  const [msgCount, setMsgCount] = useState(0);
  const [restoring, setRestoring] = useState(true);
  const [theme, setThemeState] = useState(() => localStorage.getItem("zx_theme") || "dark");

  function setTheme(t) {
    localStorage.setItem("zx_theme", t);
    applyTheme(t);
    setThemeState(t);
  }

  useEffect(() => {
    applyTheme(localStorage.getItem("zx_theme") || "dark");
    let active = true;
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      window._authToken = session?.access_token;
      if (event === "SIGNED_OUT" && !window._adminToken) {
        clearSession();
        setUser(null);
        setAdminUser(null);
      }
    });
    async function restore() {
      try {
        const adminToken = sessionStorage.getItem("zx_admin_token");
        if (adminToken && !recoveryLink) {
          const res = await fetch(BASE_URL + "/admin/session", { headers: { Authorization: "AdminBearer " + adminToken } });
          if (res.ok) {
            const account = await res.json();
            if (active) { window._adminToken = adminToken; setAdminUser(account); }
            return;
          }
          if (res.status === 401 || res.status === 403) sessionStorage.removeItem("zx_admin_token");
        }
        const { data: { session } } = await supabase.auth.getSession();
        if (!session || recoveryLink) return;
        const account = await loadAccount(session);
        if (active) setUser(account);
      } catch {
        if (active) clearSession();
      } finally {
        if (active) setRestoring(false);
      }
    }
    restore();
    return () => { active = false; subscription.unsubscribe(); };
  }, []);

  function handleLogin(data) { localStorage.removeItem("zx_admin_mode"); setUser(data); }
  function handleAdminLogin({ email, token }) {
    sessionStorage.setItem("zx_admin_token", token);
    window._adminToken = token;
    setAdminUser({ email });
  }
  async function handleLogout() {
    if (adminUser) {
      try {
        const res = await fetch(BASE_URL + "/admin/session", { method: "DELETE", headers: { Authorization: "AdminBearer " + window._adminToken } });
        if (!res.ok && res.status !== 401 && res.status !== 403) throw new Error();
      } catch {
        window.alert("Could not sign out. Please try again.");
        return;
      }
    } else await supabase.auth.signOut({ scope: "local" });
    clearSession();
    setUser(null);
    setAdminUser(null);
    setActive("planner");
  }

  function handleUpdate(updatedUser) {
    const prevBadges = new Set(user.badges || []);
    setUser(updatedUser);
    const freshBadge = (updatedUser.badges || []).find((b) => !prevBadges.has(b));
    if (freshBadge) {
      const badge = ALL_BADGES.find((b) => b.id === freshBadge);
      setNewBadge(badge);
      setTimeout(() => setNewBadge(null), 3000);
    }
  }

  function handleUserUpdate(updatedUser) { setUser(updatedUser); }

  function navigateTo(page) {
    setPrevActive(active);
    setActive(page);
    setShowNotifs(false);
  }

  function goBack() { setActive(prevActive); }

  useEffect(() => {
    if (!user) return;
    const ping = () =>
      fetch(`${BASE_URL}/heartbeat`, {
        method: "POST",
        headers: { Authorization: "Bearer " + window._authToken },
      }).catch(() => {});

    const pollCounts = async () => {
      try {
        const [nr, mr] = await Promise.all([
          fetch(`${BASE_URL}/notifications/unread-count`, { headers: { Authorization: "Bearer " + window._authToken } }),
          fetch(`${BASE_URL}/msg/unread-count`, { headers: { Authorization: "Bearer " + window._authToken } }),
        ]);
        if (nr.ok) { const d = await nr.json(); setNotifCount(d.count || 0); }
        if (mr.ok) { const d = await mr.json(); setMsgCount(d.count || 0); }
      } catch { /* Keep the last unread counts until the next poll. */ }
    };

    ping();
    pollCounts();
    const id1 = setInterval(ping, 60000);
    const id2 = setInterval(pollCounts, 15000);
    return () => { clearInterval(id1); clearInterval(id2); };
  }, [user]);

  if (restoring) return <><div style={{ display: "flex", flexDirection: "column", gap: 16, alignItems: "center", justifyContent: "center", minHeight: "100vh" }}><Spinner /><div style={{ color: COLORS.accent, fontFamily: "StudyLines,'Syne',sans-serif", fontSize: 20, fontWeight: 700, letterSpacing: "-0.5px" }}>Waking up server…</div></div></>;
  if (adminUser) return <AdminPanel adminEmail={adminUser.email} onLogout={handleLogout} />;
  if (!user) return <AuthScreen onLogin={handleLogin} onAdminLogin={handleAdminLogin} />;

  const pages = {
    planner: PlannerPage,
    questions: QuestionsPage,
    summary: SummaryPage,
    badges: BadgesPage,
    leaderboard: LeaderboardPage,
  };

  function renderPage() {
    if (active === "profile") return <ProfilePage user={user} onUserUpdate={handleUserUpdate} onBack={goBack} onLogout={handleLogout} />;
    if (active === "connect") return <ZuxterConnect user={user} onUserUpdate={handleUserUpdate} />;
    if (active === "support") return <SupportPage user={user} />;
    if (active === "messages") return <MessagingPage user={user} />;
    const Page = pages[active];
    if (Page) return <Page user={user} onUpdate={handleUpdate} currentUser={user} />;
    return null;
  }

  const sidebarWithMsg = (
    <Sidebar
      user={user}
      active={active}
      showNotifs={showNotifs}
      setShowNotifs={setShowNotifs}
      notifCount={notifCount}
      msgCount={msgCount}
      navigateTo={navigateTo}
      handleLogout={handleLogout}
    />
  );

  return (
    <ThemeContext.Provider value={{ theme, setTheme }}>
      <>
        <div className="main-container" onClick={(e) => { if (showNotifs && !e.target.closest(".notif-panel") && !e.target.closest(".notif-btn")) setShowNotifs(false); }}>
          <style>{getCss()}</style>

          {sidebarWithMsg}

          <MobileTopBar
            user={user}
            active={active}
            notifCount={notifCount}
            msgCount={msgCount}
            onAvatarClick={() => navigateTo("profile")}
            onNotifClick={() => setShowNotifs((v) => !v)}
            onMsgClick={() => navigateTo("messages")}
            onSupportClick={() => navigateTo("support")}
          />

          {showNotifs && (
            <div className="notif-panel">
              <NotificationsPanel user={user} onClose={() => setShowNotifs(false)} onNavigate={navigateTo} />
            </div>
          )}

          <main className="main-scroll">
            {renderPage()}
          </main>

          <MobileBottomNav active={active} setActive={navigateTo} />

          {newBadge && (
            <div className="badge-toast" style={{ position: "fixed", bottom: 28, right: 28, background: COLORS.surface, border: `1px solid ${COLORS.gold}55`, borderRadius: 16, padding: "16px 22px", boxShadow: `0 8px 32px ${COLORS.gold}22`, animation: "badgePop .5s ease", display: "flex", alignItems: "center", gap: 14, zIndex: 999 }}>
              <span style={{ fontSize: 36 }}>{newBadge.icon}</span>
              <div>
                <div style={{ fontSize: 11, color: COLORS.gold, fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Badge Unlocked!</div>
                <div style={{ fontFamily: "StudyLines,'Syne',sans-serif", fontWeight: 700, fontSize: 16, marginTop: 2 }}>{newBadge.label}</div>
                <div style={{ fontSize: 12, color: COLORS.muted, marginTop: 3 }}>{newBadge.desc}</div>
              </div>
            </div>
          )}
        </div>
      </>
    </ThemeContext.Provider>
  );
}
