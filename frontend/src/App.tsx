import { Suspense, lazy, useEffect } from "react";
import { Navbar } from "./components/Navbar";
import { Toast, WakingBanner } from "./components/StatusBanners";
import { useRoute } from "./lib/route";
import { AnalyticsProvider } from "./state/AnalyticsContext";
import { useChat } from "./state/useChat";
import { Analyst } from "./views/Analyst";
import { Home } from "./views/Home";
import { LiveSetup } from "./views/LiveSetup";

const Overview = lazy(() => import("./views/Overview").then((module) => ({ default: module.Overview })));
const MlEval = lazy(() => import("./views/MlEval").then((module) => ({ default: module.MlEval })));

function Shell() {
  const { route, navigate } = useRoute();
  const chat = useChat();

  useEffect(() => {
    document.title = route === "home" ? "Clickstream Attention | See where attention drops" : "Clickstream Attention";
  }, [route]);

  return (
    <>
      <Navbar route={route} />
      <main className="mx-auto max-w-6xl px-4 pb-24 pt-28 sm:px-6">
        <WakingBanner />
        {route === "home" && <Home navigate={navigate} />}
        <Suspense fallback={<div className="glass h-72 animate-pulse" aria-busy="true" />}>
          {route === "overview" && <Overview />}
          {route === "ml" && <MlEval />}
        </Suspense>
        {route === "analyst" && <Analyst chat={chat} />}
        {route === "setup" && <LiveSetup />}
      </main>
      <Toast />
    </>
  );
}

export default function App() {
  return (
    <AnalyticsProvider>
      <Shell />
    </AnalyticsProvider>
  );
}
