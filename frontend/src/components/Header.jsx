const NAV = [
  { go: "home", label: "서비스 소개" },
  { go: "console", label: "CCTV 분석 관제" },
  { go: "guide", label: "이용 가이드" },
];

export default function Header({ tab, onGo, theme, onToggleTheme }) {
  return (
    <header className="top">
      <div className="logo" onClick={() => onGo("home")}>
        <span className="logo-mark">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round"><path d="M12 2.5 4 5.5v6c0 5 3.4 8.6 8 10 4.6-1.4 8-5 8-10v-6z"/><circle cx="12" cy="11" r="2.6" fill="currentColor" stroke="none"/></svg>
        </span>
        WatchOut!
      </div>
      <nav className="nav">
        {NAV.map((n) => (
          <button key={n.go} type="button" aria-current={tab === n.go ? "page" : undefined} onClick={() => onGo(n.go)}>
            {n.label}
          </button>
        ))}
      </nav>
      <div className="top-right">
        <button
          className="icon-btn"
          type="button"
          aria-label={theme === "light" ? "다크 모드로 전환" : "화이트 모드로 전환"}
          title={theme === "light" ? "다크 모드" : "화이트 모드"}
          onClick={onToggleTheme}
        >
          {theme === "light" ? (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
          )}
        </button>
        <button className="icon-btn" type="button" aria-label="알림">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0"/></svg>
          <i className="badge"></i>
        </button>
        <div className="user">
          <div className="user-txt">김점주 님<small>무인24 강남역삼점</small></div>
          <span className="avatar">김</span>
        </div>
      </div>
    </header>
  );
}
