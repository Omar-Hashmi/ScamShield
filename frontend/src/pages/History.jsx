import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import AppHeader from '../components/AppHeader.jsx';
import { api } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';

const LABELS = { text: 'Message', url: 'Link', image: 'Screenshot', phone: 'Phone number' };
const verdictLabel = { safe: 'Looks safe', suspicious: 'Suspicious', scam: 'Likely a scam', unknown: 'Inconclusive' };

export default function History() {
  const { user, loading: authLoading } = useAuth();
  const [scans, setScans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (authLoading) return;
    if (!user) { setLoading(false); return; }
    setLoading(true);
    api.listScans()
      .then((data) => setScans(data.scans || []))
      .catch((err) => setError(err.message || 'Could not load your scan history.'))
      .finally(() => setLoading(false));
  }, [user, authLoading]);

  return (
    <div className="dashboard-page">
      <AppHeader />
      <main className="history-main">
        <p className="dashboard-eyebrow">YOUR ACCOUNT</p>
        <h1>Scan history</h1>
        <p className="dashboard-subtitle">{user ? 'Results saved while you were signed in.' : 'Scan results are saved here when you are signed in.'}</p>
        {!authLoading && !user && (
          <section className="history-empty history-login-required">
            <h2>Sign in required to save history</h2>
            <p>Guest scans are not saved. Sign in to keep future scan results here; you can continue checking content without an account.</p>
            <Link className="dashboard-cta" to="/login">Log in to save scans <span aria-hidden="true">→</span></Link>
          </section>
        )}
        {authLoading && <p className="history-state" aria-busy="true">Loading account…</p>}
        {user && loading && <p className="history-state" aria-busy="true">Loading your history…</p>}
        {user && error && <p className="form-alert" role="alert">{error}</p>}
        {user && !loading && !error && scans.length === 0 && (
          <section className="history-empty">
            <h2>No saved scans yet</h2>
            <p>Your future scans will appear here. You can check suspicious content without signing in.</p>
            <Link className="dashboard-cta" to="/scan?mode=text">Check suspicious content <span aria-hidden="true">→</span></Link>
          </section>
        )}
        {user && scans.length > 0 && (
          <div className="history-list">
            {scans.map((scan) => {
              const verdict = scan.result?.verdict || 'unknown';
              return (
                <article className="history-item" key={scan.id}>
                  <div className="history-item-top">
                    <span className={`history-verdict history-${verdict}`}>{verdictLabel[verdict] || verdictLabel.unknown}</span>
                    <time dateTime={scan.createdAt}>{new Date(scan.createdAt).toLocaleString()}</time>
                  </div>
                  <strong>{LABELS[scan.inputType] || 'Scan'}: {scan.input?.label || 'Submitted content'}</strong>
                  {scan.result?.riskScore !== null && scan.result?.riskScore !== undefined && <span className="history-score">Estimated risk {scan.result.riskScore}/100</span>}
                  {scan.result?.reasons?.length > 0 && <p>{scan.result.reasons[0]}</p>}
                </article>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
