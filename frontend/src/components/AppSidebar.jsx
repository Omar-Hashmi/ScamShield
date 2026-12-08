import { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { GlobeIcon, ImageIcon, MessageIcon, PhoneIcon, ShieldCheckIcon, TextAnalysisIcon } from './Icons.jsx';

const links = [
  { label: 'Dashboard', to: '/dashboard', end: true, icon: <ShieldCheckIcon size={19} /> },
  { label: 'Messages', to: '/scan?mode=text', mode: 'text', icon: <MessageIcon size={19} /> },
  { label: 'Web links', to: '/scan?mode=url', mode: 'url', icon: <GlobeIcon size={19} /> },
  { label: 'Screenshots', to: '/scan?mode=image', mode: 'image', icon: <ImageIcon size={19} /> },
  { label: 'Phone calls', to: '/scan?mode=phone', mode: 'phone', icon: <PhoneIcon size={19} /> },
  { label: 'Text analysis', to: '/preprocess', icon: <TextAnalysisIcon size={19} /> },
];

export default function AppSidebar() {
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem('scamshield-sidebar-collapsed') === 'true'; }
    catch { return false; }
  });
  const selectedMode = new URLSearchParams(location.search).get('mode') || 'text';

  useEffect(() => {
    document.documentElement.style.setProperty('--sidebar-width', collapsed ? '68px' : '228px');
    try { localStorage.setItem('scamshield-sidebar-collapsed', String(collapsed)); }
    catch { /* Keep the setting for this page even when storage is unavailable. */ }
  }, [collapsed]);

  return (
    <aside className={`app-sidebar${collapsed ? ' is-collapsed' : ''}`} aria-label="Main navigation">
      <div className="sidebar-tools">
        <button type="button" className="sidebar-toggle" onClick={() => setCollapsed((value) => !value)}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          <span aria-hidden="true">{collapsed ? '›' : '‹'}</span>
        </button>
      </div>
      <nav className="sidebar-links" id="main-side-nav">
        {links.map((link) => (
          <NavLink key={link.label} to={link.to} end={link.end}
            title={collapsed ? link.label : undefined} aria-label={link.label}
            className={({ isActive }) => {
              const isDashboard = link.label === 'Dashboard' && location.pathname === '/';
              const selected = link.mode
                ? location.pathname === '/scan' && selectedMode === link.mode
                : isActive || isDashboard;
              return `sidebar-link${selected ? ' active' : ''}`;
            }}>
            {link.icon && <span className="sidebar-icon">{link.icon}</span>}
            <span className="sidebar-label">{link.label}</span>
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
