import { NavLink, useLocation } from 'react-router-dom';
import { GlobeIcon, ImageIcon, MessageIcon, PhoneIcon } from './Icons.jsx';

const links = [
  { label: 'Dashboard', to: '/dashboard', end: true },
  { label: 'Messages', to: '/scan?mode=text', mode: 'text', icon: <MessageIcon size={19} /> },
  { label: 'Web links', to: '/scan?mode=url', mode: 'url', icon: <GlobeIcon size={19} /> },
  { label: 'Screenshots', to: '/scan?mode=image', mode: 'image', icon: <ImageIcon size={19} /> },
  { label: 'Phone calls', to: '/scan?mode=phone', mode: 'phone', icon: <PhoneIcon size={19} /> },
  { label: 'Text analysis', to: '/preprocess' },
];

export default function AppSidebar() {
  const location = useLocation();
  const selectedMode = new URLSearchParams(location.search).get('mode') || 'text';
  return (
    <aside className="app-sidebar" aria-label="Main navigation">
      <nav className="sidebar-links">
        {links.map((link) => (
          <NavLink key={link.label} to={link.to} end={link.end}
            className={({ isActive }) => {
              const isDashboard = link.label === 'Dashboard' && location.pathname === '/';
              const selected = link.mode
                ? location.pathname === '/scan' && selectedMode === link.mode
                : isActive || isDashboard;
              return `sidebar-link${selected ? ' active' : ''}`;
            }}>
            {link.icon && <span className="sidebar-icon">{link.icon}</span>}
            <span>{link.label}</span>
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
