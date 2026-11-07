const { preprocessContent, aiHealth, AiServiceError } = require('../services/preprocessService');

const MAX_TEXT_CHARS = Number(process.env.MAX_TEXT_CHARS || 5000);
const SOURCES = new Set(['text', 'ocr']);

// POST /api/preprocess   (anonymous allowed)
// body: { text, source?: 'text'|'ocr', redactSensitive?: boolean, includeTokenTags?: boolean }
exports.preprocess = async (req, res, next) => {
  try {
    const { text, source = 'text', redactSensitive = true, includeTokenTags = false } = req.body || {};

    if (typeof text !== 'string' || !text.trim()) {
      return res.status(400).json({ message: 'Please enter some text to analyse.', errors: { text: 'Text is required.' } });
    }
    if (text.length > MAX_TEXT_CHARS) {
      return res.status(413).json({
        message: `Text is too long. The limit is ${MAX_TEXT_CHARS} characters.`,
        errors: { text: `Maximum ${MAX_TEXT_CHARS} characters.` },
      });
    }
    if (!SOURCES.has(source)) {
      return res.status(400).json({ message: "source must be 'text' or 'ocr'.", errors: { source: 'Invalid source.' } });
    }

    const result = await preprocessContent(text, {
      source,
      redactSensitive: redactSensitive !== false,
      includeTokenTags: includeTokenTags === true,
    });
    res.json({ result });
  } catch (err) {
    if (err instanceof AiServiceError) return res.status(err.status).json({ message: err.message });
    next(err);
  }
};

// GET /api/preprocess/status  - lets the UI / ops check that the Python service is reachable
exports.status = async (_req, res) => {
  try {
    const data = await aiHealth();
    res.json({ available: true, ...data });
  } catch (err) {
    res.status(err.status || 503).json({ available: false, message: err.message });
  }
};
