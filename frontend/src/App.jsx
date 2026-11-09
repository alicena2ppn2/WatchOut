import { useCallback, useEffect, useRef, useState } from "react";
import Header from "./components/Header.jsx";
import Home from "./components/Home.jsx";
import Console from "./components/console/Console.jsx";
import { CASES } from "./data/cases.js";

export default function App() {
  const [page, setPage] = useState("home");
  const [tab, setTab] = useState("home");
  const [scrollTarget, setScrollTarget] = useState(null);
  const [cases, setCases] = useState(CASES);
  const [curId, setCurId] = useState(CASES[0].id);
  const [toastMsg, setToastMsg] = useState({ text: "", on: false });
  const toastTimer = useRef(null);
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem("wo-theme") || "light"; } catch { return "light"; }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("wo-theme", theme); } catch { /* 저장 불가 환경 */ }
  }, [theme]);

  const toast = useCallback((text) => {
    setToastMsg({ text, on: true });
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToastMsg((m) => ({ ...m, on: false })), 1800);
  }, []);

  // home | console | upload | guide
  const go = (where) => {
    const toConsole = where === "console";
    setPage(toConsole ? "console" : "home");
    setTab(where === "guide" ? "guide" : toConsole ? "console" : "home");
    setScrollTarget({ id: toConsole || where === "home" ? null : where });
  };

  // 화면 전환이 렌더된 뒤에 스크롤
  useEffect(() => {
    if (!scrollTarget) return;
    const el = scrollTarget.id && document.getElementById(scrollTarget.id);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    else window.scrollTo({ top: 0, behavior: "smooth" });
  }, [scrollTarget]);

  // result: 백엔드 분석 결과 { cases, isMock } / null이면 데모 데이터
  const onAnalyzed = (result, message) => {
    if (result) {
      setCases(result.cases);
      setCurId(result.cases[0]?.id ?? null);
      toast(message || (result.cases.length
        ? `분석 완료 — 의심 사건 ${result.cases.length}건이 감지되었습니다`
        : "분석 완료 — 의심 사건이 없습니다"));
    } else {
      setCases(CASES);
      setCurId(CASES[0].id);
      toast(message || "분석 완료 — 의심 사건 2건이 감지되었습니다");
    }
    go("console");
  };

  return (
    <>
      <Header tab={tab} onGo={go} theme={theme} onToggleTheme={() => setTheme((t) => (t === "light" ? "dark" : "light"))} />
      {page === "home"
        ? <Home onAnalyzed={onAnalyzed} onError={toast} />
        : <Console cases={cases} setCases={setCases} curId={curId} onSelect={setCurId} toast={toast} />}
      <footer>
        <span><b>WatchOut!</b> 지능형 무인매장 안심 영상 관제 솔루션</span>
        <span>고객센터 1588-0000 (24시간)</span>
      </footer>
      <div className={`toast${toastMsg.on ? " on" : ""}`}>{toastMsg.text}</div>
    </>
  );
}
