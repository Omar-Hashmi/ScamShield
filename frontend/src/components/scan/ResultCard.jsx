import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckIcon, CopyIcon } from '../Icons.jsx';

const VERDICTS = {
  safe: { label: 'Looks safe', tone: 'ok', note: 'No obvious scam signals were found. Stay careful with anything that asks for money or personal details.' },
  suspicious: { label: 'Suspicious', tone: 'warn', note: 'Some warning signs were found. Do not share personal details or click links until you have verified it.' },
  scam: { label: 'Likely a scam', tone: 'bad', note: 'This shows strong signs of fraud. Do not reply, pay, or share any codes or personal details.' },
  unknown: { label: 'Inconclusive', tone: 'muted', note: 'There is not enough evidence to estimate scam risk. Verify through an independent trusted source.' },
};

const TYPE_LABEL = { text: 'Message', url: 'Link', image: 'Screenshot', phone: 'Phone number' };
const CATEGORY_LABELS = {
  financial: 'Financial', investment: 'Investment', credential_theft: 'Credential theft',
  social_engineering: 'Social engineering', prize: 'Prize', employment: 'Employment',
  links: 'Links', delivery: 'Delivery', phishing: 'Phishing',
};
const SEVERITY_LABELS = { low: 'Low', medium: 'Medium', high: 'High' };

function ModuleFiveEvidence({ scan, signals }) {
  const module5 = signals?.module_5;
  if (!module5 && !['text', 'image'].includes(scan.inputType)) return null;
  const hits = Array.isArray(module5?.rule_hits) ? module5.rule_hits : [];

  return (
    <section className="module-five" aria-labelledby="module-five-heading">
      <div className="module-five-heading">
        <div>
          <p className="module-five-eyebrow">MODULE 5</p>
          <h3 id="module-five-heading">Rule-based evidence</h3>
        </div>
        {module5 && <span className="module-five-count">{hits.length} {hits.length === 1 ? 'rule' : 'rules'} matched</span>}
      </div>

      {!module5 ? (
        <p className="module-five-empty">Rule evidence was not included in this scan result.</p>
      ) : hits.length === 0 ? (
        <p className="module-five-empty">No configured Module 5 rules matched this content.</p>
      ) : (
        <>
          {Array.isArray(module5.categories) && module5.categories.length > 0 && (
            <div className="module-five-categories" aria-label="Matched categories">
              {module5.categories.map((category) => (
                <span className="module-five-category" key={category}>
                  {CATEGORY_LABELS[category] || category.replaceAll('_', ' ')}
                </span>
              ))}
            </div>
          )}
          <ul className="module-five-list">
            {hits.map((hit, index) => (
              <li className="module-five-hit" key={`${hit.rule_id || 'rule'}-${index}`}>
                <div className="module-five-hit-top">
                  <strong>{(hit.rule_id || 'matched-rule').replaceAll('-', ' ')}</strong>
                  {hit.severity && (
                    <span className={`module-five-severity severity-${hit.severity}`}>
                      {SEVERITY_LABELS[hit.severity] || hit.severity}
                    </span>
                  )}
                </div>
                <span className="module-five-hit-category">
                  {CATEGORY_LABELS[hit.category] || hit.category?.replaceAll('_', ' ') || 'Other'}
                </span>
                {hit.evidence && <blockquote>{hit.evidence}</blockquote>}
              </li>
            ))}
          </ul>
        </>
      )}

      <p className="module-five-caveat">
        These are matched text patterns to help explain the assessment. A rule match by itself does not prove fraud or change the risk score.
      </p>
    </section>
  );
}

// Shows the scan assessment and Module 5 rule evidence immediately after submission.
export default function ResultCard({ scan, onReset, isAuthenticated }) {
  const [copied, setCopied] = useState(false);
  const { result } = scan;
  const v = VERDICTS[result.verdict] || VERDICTS.unknown;

  const copyId = async () => {
    try {
      await navigator.clipboard.writeText(scan.scanId);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch { /* clipboard blocked - ignore */ }
  };

  return (
    <div className="result" aria-live="polite">
      <div className={`verdict verdict-${v.tone}`}>
        <span className="verdict-dot" aria-hidden="true" />
        <div>
          <h2>{v.label}</h2>
          <p>{v.note}</p>
        </div>
      </div>

      {result.riskScore !== null && (
        <div className="risk">
          <div className="risk-head"><span>Estimated scam risk</span><strong>{result.riskScore}<small>/100</small></strong></div>
          <div className="risk-bar" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={result.riskScore} aria-label="Risk score">
            <span className={`risk-fill tone-${v.tone}`} style={{ width: `${result.riskScore}%` }} />
          </div>
        </div>
      )}

      {result.confidence !== null && result.confidence !== undefined && (
        <p className="analysis-confidence">Evidence confidence: {Math.round(result.confidence * 100)}%</p>
      )}

      {result.reasons.length > 0 && (
        <div className="reasons">
          <h3>Why we think so</h3>
          <ul>{result.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
        </div>
      )}

      <ModuleFiveEvidence scan={scan} signals={result.signals} />

      {result.signals?.dataset === 'uci_sms_spam_collection' && (
        <p className="dataset-note">
          {result.signals.dataset_applicable
            ? 'Compared with English SMS examples. No dataset match cannot guarantee a message is safe.'
            : 'The English SMS dataset was not applicable to this message, so it did not affect the result.'}{' '}
          The classifier was trained on labeled English SMS examples. Source: <a href="https://www.kaggle.com/datasets/uciml/sms-spam-collection-dataset" target="_blank" rel="noreferrer">SMS Spam Collection on Kaggle</a>; original dataset: <a href="https://doi.org/10.24432/C5CC84" target="_blank" rel="noreferrer">UCI</a> (CC BY 4.0).
        </p>
      )}

      <div className="scan-id">
        <span>{TYPE_LABEL[scan.inputType]} scan ID</span>
        <code>{scan.scanId}</code>
        <button type="button" className="copy-btn" onClick={copyId} aria-label="Copy scan ID">
          {copied ? <><CheckIcon /> Copied</> : <><CopyIcon /> Copy</>}
        </button>
      </div>

      {!isAuthenticated && (
        <p className="save-history-prompt">Want to keep future results? <Link to="/login">Sign in to save your scan history</Link>.</p>
      )}
      {isAuthenticated && <Link className="save-history-prompt" to="/history">View saved scan history</Link>}
      <button type="button" className="btn-outline result-reset" onClick={onReset}>Scan something else</button>
    </div>
  );
}
