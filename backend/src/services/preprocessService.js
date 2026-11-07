/**
 * Client for the Python/FastAPI preprocessing service (Module 3).
 *
 * Other modules should import `preprocessContent` rather than calling the AI
 * service directly, e.g. in the Module 2 submission controller:
 *
 *   const { preprocessContent } = require('../services/preprocessService');
 *   const prepared = await preprocessContent(req.body.text);               // typed text
 *   const prepared = await preprocessContent(ocrText, { source: 'ocr' });  // Module 4 output
 *   // prepared.clean_text, prepared.language, prepared.entities.urls / .phones ...
 */
class AiServiceError extends Error {
  constructor(message, status = 503) {
    super(message);
    this.name = 'AiServiceError';
    this.status = status;
  }
}

const baseUrl = () => (process.env.AI_SERVICE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
const timeoutMs = () => Number(process.env.AI_SERVICE_TIMEOUT_MS || 10000);

async function call(path, { method = 'POST', body } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (process.env.AI_INTERNAL_KEY) headers['X-Internal-Key'] = process.env.AI_INTERNAL_KEY;

  let res;
  try {
    res = await fetch(`${baseUrl()}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(timeoutMs()),
    });
  } catch (err) {
    const timedOut = err && (err.name === 'TimeoutError' || err.name === 'AbortError');
    throw new AiServiceError(
      timedOut ? 'The text analysis service took too long to respond.' : 'The text analysis service is unavailable.',
      timedOut ? 504 : 503
    );
  }

  if (res.status === 401) throw new AiServiceError('Backend and AI service keys do not match (AI_INTERNAL_KEY).', 502);
  if (!res.ok) throw new AiServiceError('The text analysis service returned an error.', 502);
  return res.json();
}

/** Normalise text, identify language / code-mixing, extract URLs, phones and amounts. */
exports.preprocessContent = (text, { source = 'text', redactSensitive = true, includeTokenTags = false } = {}) =>
  call('/v1/preprocess', {
    body: { text, source, redact_sensitive: redactSensitive, include_token_tags: includeTokenTags },
  });

exports.aiHealth = () => call('/health', { method: 'GET' });
exports.AiServiceError = AiServiceError;
