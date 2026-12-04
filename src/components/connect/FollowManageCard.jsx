import React, { useState, useEffect } from "react";
import Card from "../common/Card";
import Avatar from "../common/Avatar";
import { COLORS, BASE_URL } from "../../config/constants";

export default function FollowManageCard({ user, onUserUpdate }) {
  const [tab, setTab] = useState("followers"); // "followers" | "following"
  const ids = user[tab];
  const [loaded, setLoaded] = useState(null);
  const loading = Boolean(ids?.length && loaded?.ids !== ids);
  const profiles = ids?.length && loaded?.ids === ids ? loaded.profiles : [];

  useEffect(() => {
    if (!ids?.length) return;
    let current = true;
    Promise.all(ids.map(id =>
      fetch(`${BASE_URL}/connect/user/${id}`, { headers: { "Authorization": "Bearer " + window._authToken } })
        .then(r => r.ok ? r.json() : null).catch(() => null)
    )).then(results => {
      if (current) setLoaded({ ids, profiles: results.filter(Boolean) });
    });
    return () => { current = false; };
  }, [ids]);

  async function handleUnfollow(targetId) {
    try {
      const res = await fetch(`${BASE_URL}/connect/follow/${targetId}`, {
        method: "POST", headers: { "Authorization": "Bearer " + window._authToken }
      });
      const data = await res.json();
      if (res.ok) onUserUpdate({ ...user, following: data.following, followers: data.followers });
    } catch { alert("Could not update following. Please retry."); }
  }

  function handleRemoveFollower() {
    alert("To remove a follower, you can block them from ZuxterConnect and they'll be removed.");
  }

  return (
    <Card>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
        <div style={{ fontFamily: "StudyLines,'Syne',sans-serif", fontWeight: 700, fontSize: 15 }}>Social</div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {["followers", "following"].map(t => (
            <button key={t} onClick={() => setTab(t)}
              style={{ padding: "5px 14px", borderRadius: 8, border: `1px solid ${tab === t ? COLORS.blue + "55" : COLORS.border}`, background: tab === t ? COLORS.blue + "18" : "transparent", color: tab === t ? COLORS.blue : COLORS.muted, cursor: "pointer", fontFamily: "StudyLines,'Outfit',sans-serif", fontSize: 12, fontWeight: 600, textTransform: "capitalize" }}>
              {t === "followers" ? `👥 Followers (${(user.followers || []).length})` : `➕ Following (${(user.following || []).length})`}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div style={{ color: COLORS.muted, fontSize: 13, textAlign: "center", padding: "20px 0" }}>Loading…</div>
      ) : profiles.length === 0 ? (
        <div style={{ color: COLORS.muted, fontSize: 13, textAlign: "center", padding: "20px 0" }}>
          {tab === "followers" ? "No followers yet. Share your profile!" : "You're not following anyone yet."}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {profiles.map(p => (
            <div key={p.id} style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 12, padding: "10px 12px", background: COLORS.surfaceAlt, borderRadius: 10, border: `1px solid ${COLORS.border}` }}>
              <Avatar src={p.avatar} name={p.name} size={36} />
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 600, fontSize: 13 }}>{p.name}</div>
                <div style={{ fontSize: 11, color: COLORS.muted }}>{p.email}</div>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span style={{ fontSize: 11, color: COLORS.muted }}>⭐ {p.xp || 0} XP</span>
                {tab === "following" ? (
                  <button onClick={() => handleUnfollow(p.id)}
                    style={{ background: COLORS.danger + "18", border: `1px solid ${COLORS.danger}33`, borderRadius: 7, padding: "4px 10px", color: COLORS.danger, cursor: "pointer", fontFamily: "StudyLines,'Outfit',sans-serif", fontSize: 11, fontWeight: 600 }}>
                    Unfollow
                  </button>
                ) : (
                  <button onClick={handleRemoveFollower}
                    style={{ background: COLORS.surfaceAlt, border: `1px solid ${COLORS.border}`, borderRadius: 7, padding: "4px 10px", color: COLORS.muted, cursor: "pointer", fontFamily: "StudyLines,'Outfit',sans-serif", fontSize: 11 }}>
                    Remove
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
