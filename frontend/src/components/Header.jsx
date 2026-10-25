const NAV = [
  { go: "home", label: "서비스 소개" },
  { go: "console", label: "CCTV 분석 관제" },
  { go: "guide", label: "이용 가이드 & 고객지원" },
];

export default function Header({ tab, onGo }) {
  const inConsole = tab === "console";
  return (
    <header className="top">
      <div className="logo" onClick={() => onGo("home")}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"><path d="M12 2.5 4 5.5v6c0 5 3.4 8.6 8 10 4.6-1.4 8-5 8-10v-6z"/><circle cx="12" cy="11" r="2.6" fill="currentColor" stroke="none"/></svg>
        WatchOut!
      </div>
      <button className="store" type="button">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 9h16l-1-4H5zM5 9v10h14V9M9 19v-5h6v5"/></svg>
        <span>무인24 강남역삼점</span>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"><path d="m6 9 6 6 6-6"/></svg>
      </button>
      <nav className="nav">
        {NAV.map((n) => (
          <button key={n.go} type="button" aria-current={tab === n.go ? "page" : undefined} onClick={() => onGo(n.go)}>
            {n.label}
          </button>
        ))}
      </nav>
      <div className="grow"></div>
      <div className="status">
        <span className="lbl">{inConsole ? "분석 상태:" : "AI 감지"}</span>
        <b><i className="dot"></i><span>{inConsole ? "완료" : "정상 작동중"}</span></b>
      </div>
      <button className="icon-btn" type="button" aria-label="알림">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0"/></svg>
        <i className="badge"></i>
      </button>
      <div className="user"><span className="avatar">김</span><div>김점주 님<small>매장 관리자</small></div></div>
    </header>
  );
}
