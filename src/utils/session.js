import { createClient } from "@supabase/supabase-js";
import { BASE_URL } from "../config/constants";

export const recoveryLink = new URLSearchParams(location.hash.slice(1)).get("type") === "recovery";
export const supabase = createClient(import.meta.env.VITE_SUPABASE_URL, import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY);

export async function loadAccount(session) {
  const response = await fetch(BASE_URL + "/me", {
    headers: { Authorization: "Bearer " + session.access_token },
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.msg || "Could not load account");
  return data;
}
