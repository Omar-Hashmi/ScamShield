import { useEffect, useState } from 'react';
import AppHeader from '../components/AppHeader.jsx';
import { api, ApiError } from '../api/client.js';
import '../styles/preprocess.css';

// Module 3 demo / test page. Public (anonymous scanning is allowed).
const SAMPLES = [
  { label: 'English', text: 'Congratulations!!! You have WON Rs. 5,000,000 in the lottery 🎁. Click http://bit.ly/Abc123 to claim. Call 0300-1234567' },
  { label: 'Roman Urdu', text: 'Aapka account block ho gaya hai. Foran click karein www.hbl-secure.xyz/login warna account band ho jayega. Plz apna OTP 482913 bhejein' },
  { label: 'Urdu', text: 'مبارک ہو! آپ نے ۵۰۰۰۰ روپے کا انعام جیتا ہے۔ اپنا شناختی کارڈ نمبر 35202-1234567-1 بھیجیں، یہ لنک نہ کھولیں' },
  { label: 'Code-mixed', text: 'آپ کا bank account verify کریں otherwise suspended ho jayega. Fr33 g1ft cl1ck n0w 💰' },
];

const LANG_COLOR = { en: 'b-blue', roman_ur: 'b-green', ur: 'b-purple', unknown: 'b-grey' };
const SENSITIVE_LABELS = {
  otp: 'OTP', atm_pin: 'ATM PIN', pin: 'PIN', cvv: 'CVV', password: 'Password',
  cnic: 'CNIC', payment_card: 'Debit/Credit Card', debit_card: 'Debit Card', credit_card: 'Credit Card', card: 'Card',
  bank_account: 'Bank Account', bank_details: 'Bank Details', iban: 'IBAN', financial_information: 'Financial Information',
};

const sensitiveLabel = (key) => SENSITIVE_LABELS[key] || String(key).replaceAll('_', ' ');

function Badge({ children, tone = 'b-grey' }) {
  return <span className={`pp-badge ${tone}`}>{children}</span>;
}

function Result({ r }) {
  const lang = r.language;
  const ent = r.entities && typeof r.entities === 'object' ? r.entities : {};
  const urls = Array.isArray(ent.urls) ? ent.urls : [];
  const phones = Array.isArray(ent.phones) ? ent.phones : [];
  const emails = Array.isArray(ent.emails) ? ent.emails : [];
  const amounts = Array.isArray(ent.amounts) ? ent.amounts : [];
  const sensitiveCategories = Array.isArray(ent.sensitive_categories)
    ? ent.sensitive_categories.filter((category) => typeof category === 'string' && Object.prototype.hasOwnProperty.call(SENSITIVE_LABELS, category))
    : [];
  const sensitiveValues = ent.sensitive_values && typeof ent.sensitive_values === 'object' && !Array.isArray(ent.sensitive_values)
    ? ent.sensitive_values
    : {};
  const sensitiveValueCounts = Object.entries(sensitiveValues)
    .filter(([category, count]) => Object.prototype.hasOwnProperty.call(SENSITIVE_LABELS, category) && Number.isInteger(count) && count > 0);
  const sensitivity = r.sensitive && typeof r.sensitive === 'object' ? r.sensitive : {};
  const f = r.features;
  return (
    <div className="pp-result">
      <section>
        <h3>Language</h3>
        <div className="pp-row">
          <Badge tone={LANG_COLOR[lang.code]}>{lang.label}</Badge>
          <Badge>{Math.round(lang.confidence * 100)}% confidence</Badge>
          <Badge>script: {lang.script}</Badge>
          {lang.code_mixed && <Badge tone="b-orange">code-mixed</Badge>}
        </div>
        <div className="pp-dist">
          {['en', 'roman_ur', 'ur'].map((k) => (
            <div key={k} className="pp-dist-row">
              <span>{k === 'en' ? 'English' : k === 'ur' ? 'Urdu' : 'Roman Urdu'}</span>
              <div className="pp-bar"><i style={{ width: `${Math.round(lang.distribution[k] * 100)}%` }} /></div>
              <span>{lang.token_counts[k]}</span>
            </div>
          ))}
        </div>
      </section>

      <section>
        <h3>Normalised text</h3>
        <p className="pp-clean" dir="auto">{r.clean_text || '—'}</p>
        {r.truncated && <p className="pp-warn">Input was truncated to the maximum length.</p>}
      </section>

      <section>
        <h3>Tokens ({r.tokens.length})</h3>
        <div className="pp-tokens" dir="auto">
          {r.tokens.map((t, i) => <span key={i} className="pp-token">{t}</span>)}
        </div>
      </section>

      <section>
        <h3>Extracted entities</h3>
        <ul className="pp-list">
          {urls.map((u, i) => (
            <li key={`u${i}`}>🔗 <code>{u.normalized}</code> <small>domain: {u.domain}{u.is_shortened ? ' · shortened link' : ''}</small></li>
          ))}
          {phones.map((p, i) => <li key={`p${i}`}>📞 <code>{p.normalized}</code> <small>{p.country} {p.type} · from “{p.raw}”</small></li>)}
          {emails.map((e, i) => <li key={`e${i}`}>✉️ <code>{e}</code></li>)}
          {amounts.map((a, i) => <li key={`a${i}`}>💰 <code>{a.raw}</code> <small>= {a.value}{a.currency ? ` ${a.currency.toUpperCase()}` : ''}</small></li>)}

          {sensitiveCategories.map((category, i) => (
            <li key={`sensitive-category-${category}-${i}`}><strong>Sensitive category:</strong> {sensitiveLabel(category)}</li>
          ))}
          {sensitiveValueCounts.length > 0 && (
            <li><strong>Masked sensitive value counts:</strong>{' '}{sensitiveValueCounts.map(([category, count]) => `${count} ${sensitiveLabel(category)}`).join(', ')}</li>
          )}
          {sensitiveCategories.length === 0 && <li className="pp-muted">No sensitive information detected</li>}
          {!urls.length && !phones.length && !emails.length && !amounts.length && !sensitiveCategories.length && !sensitiveValueCounts.length && (
            <li className="pp-muted">No other entities found</li>
          )}
        </ul>
      </section>

      {sensitivity.redacted && (
        <section>
          <h3>Privacy</h3>
          <p className="pp-warn">
            Sensitive values were masked before analysis: {sensitivity.cnic || 0} CNIC, {sensitivity.card || 0} card, {sensitivity.otp || 0} OTP/password.
          </p>
        </section>
      )}

      <section>
        <h3>Features for the detectors</h3>
        <div className="pp-row">
          <Badge>{f.token_count} tokens</Badge>
          <Badge>{f.exclamation_count} “!”</Badge>
          <Badge>{f.emoji_count} emoji</Badge>
          <Badge>{Math.round(f.uppercase_ratio * 100)}% caps</Badge>
          <Badge>{f.negation_count} negations kept</Badge>
          <Badge>{f.url_count} URL</Badge>
          {r.normalization.examples.length > 0 && <Badge tone="b-green">{r.normalization.examples.length} spelling fixes: {r.normalization.examples.slice(0, 4).join(', ')}</Badge>}
        </div>
      </section>
    </div>
  );
}

export default function Preprocess() {
  const [text, setText] = useState('');
  const [source, setSource] = useState('text');
  const [redact, setRedact] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [online, setOnline] = useState(null);

  useEffect(() => {
    api.preprocessStatus().then(() => setOnline(true)).catch(() => setOnline(false));
  }, []);

  async function run(e) {
    e.preventDefault();
    setError('');
    if (!text.trim()) return setError('Please enter or paste some text first.');
    setBusy(true);
    try {
      const data = await api.preprocess({ text, source, redactSensitive: redact });
      setResult(data.result);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.message : 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dashboard-page">
      <AppHeader />
      <main className="pp-page">
      <div className="pp-card">
        <header className="pp-head">
          <div>
            <h1>Text preprocessing</h1>
            <p>Module 3 · English, Urdu and Roman Urdu normalisation with language identification</p>
          </div>
          <span className="pp-link">ScamShield text tools</span>
        </header>

        {online === false && (
          <p className="pp-error" role="alert">
            The Python text service is not reachable. Start it with <code>uvicorn main:app --port 8000</code> from <code>ai-service/</code>.
          </p>
        )}

        <form onSubmit={run}>
          <div className="pp-samples">
            <span>Try a sample:</span>
            {SAMPLES.map((s) => (
              <button type="button" key={s.label} className="pp-chip" onClick={() => { setText(s.text); setSource('text'); }}>{s.label}</button>
            ))}
          </div>
          <textarea
            dir="auto"
            rows={6}
            maxLength={5000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Paste a suspicious message in English, Urdu or Roman Urdu…"
            aria-label="Text to analyse"
          />
          <div className="pp-controls">
            <label>
              Source{' '}
              <select value={source} onChange={(e) => setSource(e.target.value)}>
                <option value="text">Typed / pasted text</option>
                <option value="ocr">OCR output from a screenshot</option>
              </select>
            </label>
            <label className="pp-check">
              <input type="checkbox" checked={redact} onChange={(e) => setRedact(e.target.checked)} />
              Mask CNIC / card / OTP values
            </label>
            <button className="pp-btn" disabled={busy}>{busy ? 'Analysing…' : 'Analyse text'}</button>
          </div>
        </form>

        {error && <p className="pp-error" role="alert">{error}</p>}
        {result && <Result r={result} />}
      </div>
      </main>
    </div>
  );
}
