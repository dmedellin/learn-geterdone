/* Google Analytics 4 loader with consent (first-party file; ES5 only, no eval).
 *
 * Behaviour (set BANNER_SCOPE to 'all' to ask every visitor):
 *  - Global Privacy Control on, or a stored "denied" choice: Google is never contacted.
 *  - Visitor whose time zone is in Europe (EEA, UK, Switzerland, ...), or BANNER_SCOPE 'all':
 *    nothing loads until they press Accept on the banner (Consent Mode "basic").
 *  - Everyone else: GA loads with analytics storage granted. Google still applies the
 *    region default below (denied for EEA/UK/CH by IP) if the time-zone guess was wrong.
 *  - Ads storage, ad user data and ad personalisation are always denied; Google signals off.
 *  - Every page gets an "Analytics choices" footer control that reopens the banner; declining
 *    there stops Google Analytics at once and deletes its cookies.
 *  - window.siteAnalytics.event(name, params) sends an event only when GA has loaded.
 *  - window.siteAnalytics.setChoice('granted'|'denied') changes the stored choice; .reset() clears it.
 */
(function () {
  'use strict';

  var GA_ID = 'G-3R2W18LWFZ';
  var STORAGE_KEY = 'learn-analytics-consent';
  var BANNER_SCOPE = 'europe'; // 'europe' or 'all'
  var CONSENT_REGIONS = ['AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR',
    'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE',
    'IS', 'LI', 'NO', 'GB', 'CH'];
  var EUROPE_ZONES_OUTSIDE_EUROPE_PREFIX = ['Atlantic/Reykjavik', 'Atlantic/Canary',
    'Atlantic/Madeira', 'Atlantic/Azores', 'Atlantic/Faroe', 'Arctic/Longyearbyen',
    'Asia/Nicosia', 'Asia/Famagusta'];

  var loaded = false;
  var stopped = false; // declined after loading: nothing more is sent

  function readChoice() {
    try { return window.localStorage.getItem(STORAGE_KEY); } catch (e) { return null; }
  }

  function writeChoice(value) {
    try {
      if (value === null) { window.localStorage.removeItem(STORAGE_KEY); }
      else { window.localStorage.setItem(STORAGE_KEY, value); }
    } catch (e) { /* storage blocked: the choice lasts for this page only */ }
  }

  function inEurope() {
    var zone = '';
    try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { return true; }
    if (!zone) { return true; }
    if (zone.indexOf('Europe/') === 0) { return true; }
    for (var i = 0; i < EUROPE_ZONES_OUTSIDE_EUROPE_PREFIX.length; i++) {
      if (zone === EUROPE_ZONES_OUTSIDE_EUROPE_PREFIX[i]) { return true; }
    }
    return false;
  }

  function gpcOn() {
    return navigator.globalPrivacyControl === true;
  }

  function gtag() { window.dataLayer.push(arguments); }

  function load() {
    if (loaded || GA_ID.indexOf('G-') !== 0) { return; }
    loaded = true;
    window.dataLayer = window.dataLayer || [];
    var denied = { ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' };
    gtag('consent', 'default', {
      ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied',
      analytics_storage: 'denied', region: CONSENT_REGIONS
    });
    gtag('consent', 'default', {
      ad_storage: denied.ad_storage, ad_user_data: denied.ad_user_data,
      ad_personalization: denied.ad_personalization, analytics_storage: 'granted'
    });
    if (readChoice() === 'granted') {
      gtag('consent', 'update', { analytics_storage: 'granted' });
    }
    gtag('js', new Date());
    gtag('config', GA_ID, { allow_google_signals: false, allow_ad_personalization_signals: false });
    var script = document.createElement('script');
    script.async = true;
    script.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(GA_ID);
    document.head.appendChild(script);
  }

  function removeBanner() {
    var banner = document.getElementById('ga-consent');
    if (banner && banner.parentNode) { banner.parentNode.removeChild(banner); }
  }

  function clearCookies() {
    var names = ['_ga', '_ga_' + GA_ID.slice(2)];
    var parts = window.location.hostname.split('.');
    for (var i = 0; i < names.length; i++) {
      var expired = names[i] + '=; Max-Age=0; path=/';
      document.cookie = expired;
      for (var j = 0; j < parts.length - 1; j++) {
        document.cookie = expired + '; domain=.' + parts.slice(j).join('.');
      }
    }
  }

  function setChoice(value) {
    if (value === 'granted' && gpcOn()) { return; }
    writeChoice(value);
    removeBanner();
    stopped = value !== 'granted';
    window['ga-disable-' + GA_ID] = stopped;
    if (!stopped) {
      if (loaded) { gtag('consent', 'update', { analytics_storage: 'granted' }); }
      else { load(); }
    } else {
      if (loaded) { gtag('consent', 'update', { analytics_storage: 'denied' }); }
      clearCookies();
    }
  }

  function button(label, value, className) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = className;
    b.appendChild(document.createTextNode(label));
    b.addEventListener('click', function () { setChoice(value); focusChoices(); });
    return b;
  }

  function showBanner(reopened) {
    if (document.getElementById('ga-consent')) { return; }
    var box = document.createElement('div');
    box.id = 'ga-consent';
    box.className = 'ga-consent';
    box.setAttribute('role', 'region');
    box.setAttribute('aria-label', 'Analytics cookies');
    var text = document.createElement('p');
    text.className = 'ga-consent__text';
    if (reopened) {
      text.appendChild(document.createTextNode(
        loaded && !stopped ? 'Analytics is on. ' : 'Analytics is off. '));
    }
    text.appendChild(document.createTextNode(
      'May we use Google Analytics cookies to count visits? If you accept, Google receives the ' +
      'pages you view here, your device and browser type, and your rough location. ' +
      'Nothing is used for ads.'));
    var actions = document.createElement('div');
    actions.className = 'ga-consent__actions';
    actions.appendChild(button('Accept', 'granted', 'ga-consent__button'));
    actions.appendChild(button('Decline', 'denied', 'ga-consent__button'));
    box.appendChild(text);
    box.appendChild(actions);
    document.body.appendChild(box);
    if (reopened) { actions.firstChild.focus(); }
  }

  function focusChoices() {
    var link = document.getElementById('ga-choices');
    if (link) { link.focus({ preventScroll: true }); }
  }

  // The footer control that lets every visitor change their mind. Added here because
  // analytics never runs without JavaScript, so the control is not needed without it.
  function addChoicesLink() {
    var footers = document.querySelectorAll('footer');
    var footer = footers[footers.length - 1];
    if (!footer) {
      footer = document.createElement('footer');
      footer.style.cssText = 'padding:1rem;text-align:center';
      document.body.appendChild(footer);
    }
    var link = document.createElement('button');
    link.type = 'button';
    link.id = 'ga-choices';
    link.style.cssText = 'font:inherit;color:inherit;background:none;border:0;padding:0.75rem 0;' +
      'min-height:2.75rem;text-decoration:underline;cursor:pointer';
    link.appendChild(document.createTextNode('Analytics choices'));
    link.addEventListener('click', function () {
      if (gpcOn()) {
        link.textContent = 'Analytics is off: your browser asks sites not to track you';
        return;
      }
      removeBanner();
      showBanner(true);
    });
    // Use the footer's own content column when it has one, so the control lines up with the text.
    (footer.querySelector('.in') || footer).appendChild(link);
  }

  function start() {
    addChoicesLink();
    var choice = readChoice();
    if (gpcOn() || choice === 'denied') { return; }
    if (choice === 'granted') { load(); return; }
    if (BANNER_SCOPE === 'all' || inEurope()) { showBanner(false); return; }
    load();
  }

  window.siteAnalytics = {
    event: function (name, params) {
      if (loaded && !stopped) { gtag('event', name, params || {}); }
    },
    setChoice: setChoice,
    choice: function () { return gpcOn() ? 'gpc' : readChoice(); },
    reset: function () { writeChoice(null); }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
}());
