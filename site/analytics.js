/* Google Analytics 4 loader with consent (first-party file; ES5 only, no eval).
 *
 * Behaviour (pending David's answer to consent choice 2; switch BANNER_SCOPE to 'all' for option b):
 *  - Global Privacy Control on, or a stored "denied" choice: Google is never contacted.
 *  - Visitor whose time zone is in Europe (EEA, UK, Switzerland, ...), or BANNER_SCOPE 'all':
 *    nothing loads until they press Accept on the banner (Consent Mode "basic").
 *  - Everyone else: GA loads with analytics storage granted. Google still applies the
 *    region default below (denied for EEA/UK/CH by IP) if the time-zone guess was wrong.
 *  - Ads storage, ad user data and ad personalisation are always denied; Google signals off.
 *  - window.siteAnalytics.event(name, params) sends an event only when GA has loaded.
 *  - window.siteAnalytics.setChoice('granted'|'denied') and .reset() back the privacy page.
 */
(function () {
  'use strict';

  var GA_ID = 'G-3R2W18LWFZ';
  var STORAGE_KEY = 'learn-analytics-consent';
  var PRIVACY_URL = '/privacy/';
  var BANNER_SCOPE = 'europe'; // 'europe' (recommended) or 'all'
  var CONSENT_REGIONS = ['AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR',
    'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE',
    'IS', 'LI', 'NO', 'GB', 'CH'];
  var EUROPE_ZONES_OUTSIDE_EUROPE_PREFIX = ['Atlantic/Reykjavik', 'Atlantic/Canary',
    'Atlantic/Madeira', 'Atlantic/Azores', 'Atlantic/Faroe', 'Arctic/Longyearbyen',
    'Asia/Nicosia', 'Asia/Famagusta'];

  var loaded = false;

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

  function setChoice(value) {
    writeChoice(value);
    removeBanner();
    if (value === 'granted') {
      if (loaded) { gtag('consent', 'update', { analytics_storage: 'granted' }); }
      else { load(); }
    } else if (value === 'denied' && loaded) {
      gtag('consent', 'update', { analytics_storage: 'denied' });
    }
  }

  function button(label, value, className) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = className;
    b.appendChild(document.createTextNode(label));
    b.addEventListener('click', function () { setChoice(value); });
    return b;
  }

  function showBanner() {
    if (document.getElementById('ga-consent')) { return; }
    var box = document.createElement('div');
    box.id = 'ga-consent';
    box.className = 'ga-consent';
    box.setAttribute('role', 'region');
    box.setAttribute('aria-label', 'Analytics cookies');
    var text = document.createElement('p');
    text.className = 'ga-consent__text';
    text.appendChild(document.createTextNode(
      'May we use Google Analytics cookies to count visits? Nothing is used for ads. '));
    var link = document.createElement('a');
    link.href = PRIVACY_URL;
    link.appendChild(document.createTextNode('Privacy'));
    text.appendChild(link);
    var actions = document.createElement('div');
    actions.className = 'ga-consent__actions';
    actions.appendChild(button('Accept', 'granted', 'ga-consent__button'));
    actions.appendChild(button('Decline', 'denied', 'ga-consent__button'));
    box.appendChild(text);
    box.appendChild(actions);
    document.body.appendChild(box);
  }

  function start() {
    var choice = readChoice();
    if (gpcOn() || choice === 'denied') { return; }
    if (choice === 'granted') { load(); return; }
    if (BANNER_SCOPE === 'all' || inEurope()) { showBanner(); return; }
    load();
  }

  window.siteAnalytics = {
    event: function (name, params) {
      if (loaded) { gtag('event', name, params || {}); }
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
