"use strict";
// Separate, release-gated public flags; never contains owner data or service secrets.
// Enabling this requires verified real OAuth and owner/non-owner server checks.
window.AAA_COMMAND_CENTER_CONFIG = Object.freeze({
  enabled: true,
  privateHostingVerified: true,
  url: window.AAA_IDENTITY_CONFIG?.url,
  publishableKey: window.AAA_IDENTITY_CONFIG?.publishableKey
});
