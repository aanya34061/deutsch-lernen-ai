import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import PremiumFeatureLock from '../components/PremiumFeatureLock';
import { cancelOwnPayment, createSubscriptionOrder, getSubscriptionPricing, getSubscriptionStatus, verifyRazorpayPayment } from '../services/api';

const COUNTRY_CODES = 'AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW'.split(' ');
const REGION_NAMES = new Intl.DisplayNames([typeof navigator !== 'undefined' ? navigator.language : 'en'], { type: 'region' });
const COUNTRY_OPTIONS = COUNTRY_CODES.map((code) => [code, REGION_NAMES.of(code) || code]).sort((a, b) => a[1].localeCompare(b[1]));
const COUNTRY_NAMES = Object.fromEntries(COUNTRY_OPTIONS);

function initialCountry() {
  try {
    const region = new Intl.Locale(navigator.language).region;
    return COUNTRY_CODES.includes(region) ? region : '';
  } catch { return ''; }
}

function loadRazorpay() {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.onload = resolve;
    script.onerror = () => reject(new Error('Razorpay Checkout could not be loaded. Check your connection and try again.'));
    document.head.appendChild(script);
  });
}

function currencyLabel(price) {
  if (!price) return null;
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: price.currency }).format(price.amount_major);
}

import PolicyLinks from './PolicyLinks'
export default function SubscriptionPage({ checkoutMode = false }) {
  const navigate = useNavigate();
  const [country, setCountry] = useState(initialCountry);
  const [confirmed, setConfirmed] = useState(false);
  const [price, setPrice] = useState(null);
  const [priceLoading, setPriceLoading] = useState(false);
  const [subscription, setSubscription] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { getSubscriptionStatus().then(setSubscription).catch(() => {}); }, []);
  useEffect(() => {
    let current = true;
    setPrice(null);
    setError('');
    if (!/^[A-Za-z]{2}$/.test(country)) { setPriceLoading(false); return () => { current = false; }; }
    setPriceLoading(true);
    getSubscriptionPricing(country.toUpperCase())
      .then((result) => { if (current) setPrice(result); })
      .catch((err) => { if (current) setError(err.response?.data?.detail || 'We could not load pricing for this billing country. Please choose another country or try again.'); })
      .finally(() => { if (current) setPriceLoading(false); });
    return () => { current = false; };
  }, [country]);

  const [accepted,setAccepted] = useState(false);
  const startCheckout = async () => {
    setError('');
    if (!/^[A-Za-z]{2}$/.test(country) || !accepted || !confirmed) {
      setError('Select your billing country and confirm that it is correct before checkout.');
      return;
    }
    setLoading(true);
    try {
      if (!price?.quote_id) throw new Error('Pricing is still loading. Please wait a moment and try again.');
      const order = await createSubscriptionOrder(country.toUpperCase(), price.quote_id);
      sessionStorage.setItem('deutsch_pending_payment_id', order.payment_id);
      if (order.provider === 'paypal') {
        window.location.assign(order.approval_url);
        return;
      }
      await loadRazorpay();
      const checkout = new window.Razorpay({
        key: order.key_id,
        amount: order.amount_minor,
        currency: order.currency,
        name: order.name,
        description: 'Premium access for 90 days · one-time payment',
        order_id: order.provider_order_id,
        handler: async (response) => {
          try {
            const result = await verifyRazorpayPayment({
              order_id: response.razorpay_order_id,
              payment_id: response.razorpay_payment_id,
              signature: response.razorpay_signature,
            });
            if (result.status === 'active') navigate(`/payment/success?payment_id=${encodeURIComponent(order.payment_id)}`, { replace: true });
            else navigate(`/payment/pending?payment_id=${encodeURIComponent(order.payment_id)}`, { replace: true });
          } catch (verifyError) {
            setError(verifyError.response?.data?.detail || 'Payment is awaiting server verification. You can safely check its status.');
            navigate(`/payment/pending?payment_id=${encodeURIComponent(order.payment_id)}`, { replace: true });
          }
        },
        modal: { ondismiss: () => {
          cancelOwnPayment(order.payment_id).catch(() => {});
          navigate(`/payment/failed?cancelled=1&payment_id=${encodeURIComponent(order.payment_id)}`);
        } },
        theme: { color: '#2458d3' },
      });
      checkout.on('payment.failed', () => {
        navigate(`/payment/failed?payment_id=${encodeURIComponent(order.payment_id)}`);
      });
      checkout.open();
    } catch (err) {
      const timedOut = err.code === 'ECONNABORTED' || err.code === 'ETIMEDOUT';
      setError(err.response?.data?.detail || (timedOut
        ? 'Checkout is taking longer than expected. No payment was taken. Wait a moment and try again; we will safely reuse the same order if it was created.'
        : err.message?.includes('Pricing is still loading')
          ? err.message
          : 'We could not start secure checkout. Please try again in a moment.'));
      setLoading(false);
    }
  };

  const selectedCountryName = COUNTRY_NAMES[country.toUpperCase()] || (country.length === 2 ? 'Other country' : '');
  const activeSubscription = subscription?.is_active;

  return (
    <div className="subscription-page container py-4 py-lg-5">
      {!checkoutMode && <section className="subscription-hero mb-5">
        <div className="subscription-hero-copy">
          <span className="subscription-eyebrow"><span className="subscription-eyebrow-dot" /> A calmer way to make progress</span>
          <h1>Make German practice <em>part of your day.</em></h1>
          <p>Get a little more support when you need it: thoughtful AI tutoring, a personal study library, and practice shaped around what you’re learning.</p>
          <div className="subscription-hero-points"><span><i className="bi bi-check2" /> Your pace, your level</span><span><i className="bi bi-check2" /> One simple payment</span></div>
        </div>
        <div className="subscription-hero-art" aria-label="Premium includes a tutor, notes, and daily practice">
          <div className="hero-orbit hero-orbit-one" /><div className="hero-orbit hero-orbit-two" />
          <div className="hero-art-top"><span className="hero-art-mark"><i className="bi bi-stars" /></span><span>YOUR STUDY SPACE</span><span className="hero-art-live"><i /> ready</span></div>
          <div className="hero-art-title">A little every day<br /><strong>macht den Unterschied.</strong></div>
          <div className="hero-study-stack">
            <div className="hero-study-item"><span className="hero-study-icon tutor"><i className="bi bi-chat-heart" /></span><span><strong>AI Tutor</strong><small>Ask, practise, understand</small></span><i className="bi bi-arrow-up-right ms-auto" /></div>
            <div className="hero-study-item"><span className="hero-study-icon notes"><i className="bi bi-journal-text" /></span><span><strong>My Notes</strong><small>Your own learning library</small></span><i className="bi bi-arrow-up-right ms-auto" /></div>
            <div className="hero-study-item"><span className="hero-study-icon questions"><i className="bi bi-patch-question" /></span><span><strong>Question Bank</strong><small>Practice that sticks</small></span><i className="bi bi-arrow-up-right ms-auto" /></div>
          </div>
          <div className="hero-art-foot"><span>GERMAN · A1 — B1</span><span><i className="bi bi-sparkle" /> Your next step awaits</span></div>
        </div>
      </section>}

      {activeSubscription && <div className="alert alert-success d-flex flex-wrap justify-content-between align-items-center gap-2 mb-4">
        <span><i className="bi bi-patch-check-fill me-2" /><strong>Premium is active</strong> through {new Date(subscription.expires_at).toLocaleDateString()}.</span>
        <Link className="btn btn-sm btn-outline-success" to="/subscription/status">View status</Link>
      </div>}
      {error && <div className="alert alert-warning" role="alert">{error}</div>}

      <div className="row justify-content-center g-4 mb-5">
        <div className="col-12 col-lg-7 col-xl-7">
          <section className="premium-price-card h-100">
            <div className="premium-plan-heading">
              <div><span className="premium-plan-kicker">THE COMPLETE STUDY TOOLKIT</span><h2 className="h3 fw-bold mb-1">Premium Access</h2><p className="text-muted mb-0">More confidence, one useful session at a time.</p></div>
              <span className="premium-plan-spark"><i className="bi bi-stars" /></span>
            </div>
            <div className="premium-price-wrap"><div className="premium-price-line"><strong>{price ? currencyLabel(price) : priceLoading ? <span className="premium-price-loading">Updating price…</span> : '—'}</strong>{price && <span>/ 3 months</span>}</div><span className="premium-validity"><i className="bi bi-calendar2-check" /> 90 days of access</span></div>
            <div className="premium-rule" />
            <label className="form-label fw-semibold" htmlFor="billing-country">Where are you billed?</label>
            <select
              id="billing-country"
              className="form-control form-control-lg"
              value={country}
              onChange={(event) => { setCountry(event.target.value); setConfirmed(false); }}
            >
              <option value="">Select your billing country</option>
              {COUNTRY_OPTIONS.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
            </select>
            <div className="form-text mb-3">{selectedCountryName ? `${selectedCountryName} · ${price ? `${price.currency} via ${price.payment_provider === 'razorpay' ? 'Razorpay' : 'PayPal'}` : priceLoading ? 'Loading regional price…' : ''}` : 'Choose the country where you are billed to see its price.'} {price?.base_amount_usd ? `Converted from $${price.base_amount_usd} USD using the ${price.exchange_rate_date} reference rate (${price.exchange_rate_source}).` : ''}</div>
            <label className="form-check mb-3">
              <input className="form-check-input" type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
              <span className="form-check-label">I confirm this is my billing country.</span>
            </label>
            <ul className="premium-benefits list-unstyled mb-4">
              {['Full AI Tutor access', 'Personal My Notes library', 'Complete Question Bank access', 'A1, A2, and B1 learning support', 'Access for 90 days', 'One-time payment · no automatic renewal'].map((benefit) => <li key={benefit}><i className="bi bi-check-circle-fill" />{benefit}</li>)}
            </ul>
            <PolicyLinks external />
            <label className="mb-3"><input type="checkbox" checked={accepted} onChange={e=>setAccepted(e.target.checked)} /> I agree to the Terms and the displayed one-time price, acknowledge the privacy, refund, cancellation and delivery policies and request immediate access after verification for 90 days without automatic renewal.</label>
            <button className="btn btn-primary btn-lg w-100 premium-checkout-button" onClick={startCheckout} disabled={loading || !price || !accepted || !confirmed}>
              {loading ? <><span className="spinner-border spinner-border-sm me-2" />Preparing checkout…</> : 'Get Premium Access'}
            </button>
            <div className="premium-checkout-trust"><i className="bi bi-shield-check" /><span><strong>Secure checkout</strong><small>Handled by Razorpay or PayPal. We never see your card details.</small></span><i className="bi bi-lock-fill ms-auto" /></div>
          </section>
        </div>
        <div className="col-12 col-lg-5 col-xl-4">
          <section className="premium-side-card mb-3">
            <h2 className="h5 fw-bold">Premium features</h2>
            <div className="premium-feature-row"><i className="bi bi-robot" /><div><strong>Personal AI Tutor</strong><p>Ask grammar questions and practise conversations with the existing AI tutor.</p></div></div>
            <div className="premium-feature-row"><i className="bi bi-journal-text" /><div><strong>My Notes</strong><p>Keep your generated, edited, and saved learning notes together.</p></div></div>
            <div className="premium-feature-row"><i className="bi bi-patch-question" /><div><strong>Question Bank</strong><p>Review material-based questions and keep your attempts.</p></div></div>
          </section>
          <section className="premium-side-card"><h2 className="h5 fw-bold">How Premium works</h2><ol className="premium-steps"><li>Confirm your billing country and its displayed price.</li><li>Pay once using Razorpay in INR or PayPal in USD.</li><li>Backend verification activates Premium for 90 days.</li><li>Purchase again any time to extend your access.</li></ol><p className="small text-muted mb-0">If you repurchase before expiry, the new 90 days begin when your current access ends.</p></section>
        </div>
      </div>

      <section className="premium-comparison mb-5">
        <h2 className="h4 fw-bold text-center mb-3">Free and Premium access</h2>
        <div className="table-responsive"><table className="table align-middle"><thead><tr><th>Feature</th><th>Free</th><th>Premium</th></tr></thead><tbody>
          <tr><td>Existing free learning features</td><td><i className="bi bi-check-lg text-success" /> Available</td><td><i className="bi bi-check-lg text-success" /> Available</td></tr>
          <tr><td>AI Tutor</td><td><i className="bi bi-lock-fill text-muted" /> Locked</td><td><i className="bi bi-check-lg text-success" /> Full access</td></tr>
          <tr><td>My Notes</td><td><i className="bi bi-lock-fill text-muted" /> Locked</td><td><i className="bi bi-check-lg text-success" /> Full access</td></tr>
          <tr><td>Question Bank</td><td><i className="bi bi-lock-fill text-muted" /> Locked</td><td><i className="bi bi-check-lg text-success" /> Full access</td></tr>
          <tr><td>Subscription validity</td><td>Not applicable</td><td>90 days · one-time payment</td></tr>
        </tbody></table></div>
      </section>

      <section className="premium-faq mb-5">
        <div className="premium-faq-heading"><span className="premium-plan-kicker">GOOD TO KNOW</span><h2 className="h4 fw-bold mb-2">A few things you might be wondering</h2><p>Clear answers before you decide.</p></div>
        <div className="premium-faq-grid">
          {[
            ['How long does my subscription last?', 'Premium lasts for 90 days, starting when the payment is verified by our server. Your status page shows the recorded start and expiry dates.'],
            ['Will my subscription renew automatically?', 'No. Premium is a single, one-time purchase. We do not save a recurring payment instruction or charge you again automatically.'],
            ['Can I use Premium on multiple devices?', 'Yes. Premium is attached to your Deutsch Lernen AI account. Sign in with that same account on another device to use your active access.'],
            ['What happens when my subscription expires?', 'The AI Tutor, My Notes, and Question Bank become locked until you purchase another period. Your other learning features continue under their current access rules.'],
            ['Can I purchase Premium again?', 'Yes, you can buy another 90-day period whenever you like. If your current access is still active, the new period is added after its existing expiry date.'],
            ['What happens to my saved notes after expiration?', 'Your notes, question attempts, and learning progress stay associated with your account. They are not deleted when Premium expires, and you can access them again after Premium is active.'],
            ['Which payment methods are supported?', 'Customers billing in India pay ₹99 INR through Razorpay. Elsewhere, the price is the local-currency equivalent of $10 USD, calculated using the displayed reference rate, and paid through PayPal. PayPal support depends on the local currency and merchant account.'],
          ].map(([question, answer], index) => <article className="premium-faq-item" key={question}><span className="premium-faq-number">{String(index + 1).padStart(2, '0')}</span><div><h3>{question}</h3><p>{answer}</p></div></article>)}
        </div>
      </section>

      <div className="premium-support-note"><i className="bi bi-shield-lock-fill" /><div><strong>Secure payment and support</strong><p className="mb-1">Payments are handled by Razorpay or PayPal. International prices are calculated from a dated reference rate and rounded to the selected currency's smallest unit. This app does not store card numbers or security codes. Access is granted only after backend payment verification; redirects alone never mark an order successful.</p><p className="mb-0">For payment support, see <a href="/contact">Contact Us</a>. Refund status is reflected only after provider confirmation.</p></div></div>
    </div>
  );
}
