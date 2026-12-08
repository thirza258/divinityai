import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";

// Shared session loader for the new platform pages. Loading the session also
// fetches the CSRF token that every write request needs.
export function useSession() {
  const [user, setUser] = useState(null);
  const [state, setState] = useState("loading");
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    setState("loading");
    try {
      const data = await apiRequest("/auth/session");
      setUser(data.user || null);
      setError("");
      setState("ready");
    } catch (err) {
      setError(err.message);
      setState("error");
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await apiRequest("/auth/session");
        if (!active) return;
        setUser(data.user || null);
        setState("ready");
      } catch (err) {
        if (!active) return;
        setError(err.message);
        setState("error");
      }
    })();
    return () => { active = false; };
  }, []);

  const signOut = useCallback(async () => {
    await apiRequest("/auth/logout", { method: "POST" });
    setUser(null);
  }, []);

  return { user, setUser, state, error, reload, signOut };
}

export function withQuery(path, params) {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== "" && value != null),
  ).toString();
  return query ? `${path}?${query}` : path;
}

export function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}