import { useEffect, useState } from "react";

export function useCurrentTime() {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 60000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

export function timeAgo(ts, now, compact = false) {
  if (!ts) return "";
  const minutes = Math.floor((now - new Date(ts).getTime()) / 60000);
  if (minutes < 1) return "just now";
  const suffix = compact ? "" : " ago";
  if (minutes < 60) return minutes + "m" + suffix;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return hours + "h" + suffix;
  return compact ? new Date(ts).toLocaleDateString() : Math.floor(hours / 24) + "d ago";
}
