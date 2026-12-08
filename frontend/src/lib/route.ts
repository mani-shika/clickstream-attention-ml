import { useCallback, useEffect, useState } from "react";

export const ROUTES = [
  { id: "home", label: "Home" },
  { id: "overview", label: "Overview" },
  { id: "ml", label: "ML & Eval" },
  { id: "analyst", label: "AI Analyst" },
  { id: "setup", label: "Live Setup" },
] as const;

export type RouteId = (typeof ROUTES)[number]["id"];

function parse(hash: string): RouteId {
  const id = hash.replace(/^#\/?/, "");
  return ROUTES.find((route) => route.id === id)?.id ?? "home";
}

export function useRoute(): { route: RouteId; navigate: (id: RouteId) => void } {
  const [route, setRoute] = useState<RouteId>(() => parse(window.location.hash));

  useEffect(() => {
    const onChange = () => {
      setRoute(parse(window.location.hash));
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const navigate = useCallback((id: RouteId) => {
    window.location.hash = `#/${id}`;
  }, []);

  return { route, navigate };
}
