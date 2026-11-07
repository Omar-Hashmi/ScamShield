import BrandPanel from './BrandPanel.jsx';
import Logo from './Logo.jsx';
import { Link } from 'react-router-dom';
import { ArrowIcon } from './Icons.jsx';

export default function AuthLayout({ children }) {
  return (
    <main className="auth-shell">
      <BrandPanel />
      <section className="form-panel">
        <div className="auth-topbar">
          <Link className="auth-back" to="/dashboard"><ArrowIcon size={16} /> Back to scanners</Link>
        </div>
        <div className="mobile-logo"><Logo variant="dark" size={44} /></div>
        <div className="form-wrap">{children}</div>
      </section>
    </main>
  );
}
