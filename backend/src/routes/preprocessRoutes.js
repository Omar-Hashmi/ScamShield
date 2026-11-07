const router = require('express').Router();
const rateLimit = require('express-rate-limit');
const { preprocess, status } = require('../controllers/preprocessController');

const limiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 200,
  standardHeaders: true,
  legacyHeaders: false,
  message: { message: 'Too many requests. Please try again in a few minutes.' },
});

router.get('/status', status);
router.post('/', limiter, preprocess); // Module 3 works without Module 1 login.

module.exports = router;
