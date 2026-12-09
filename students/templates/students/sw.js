/*
 * Service worker for the "no connection to the school server" page.
 *
 * Rendered by students/ops_views.py::offline_service_worker — this file is a
 * Django template, not a static file, so the feature can be switched per
 * deployment and the cache name can be bumped in one place.
 *
 * Rules this worker follows, in order of importance:
 *
 *   1. It NEVER caches a page, an API response, a form post or a student
 *      photo. The only thing in the cache is the static offline page. A cached
 *      page of real data would be a second copy of the school database and
 *      would show stale marks/attendance as if they were current.
 *   2. It only answers with the offline page for a top-level page navigation.
 *      Everything else (static assets, downloads, POSTs) goes to the network
 *      untouched, so normal behaviour is identical to "no worker at all".
 *   3. When the feature is off (`offline_enabled` false) it unregisters itself
 *      and deletes its cache, so a browser that saw an earlier enabled
 *      deployment does not keep serving a stale offline page.
 */
'use strict';

var OFFLINE_ENABLED = {{ offline_enabled|yesno:"true,false" }};
var OFFLINE_URL = '{{ offline_url|escapejs }}';
var CACHE_NAME = 'sms-offline-{{ cache_version|escapejs }}';

self.addEventListener('install', function (event) {
    if (!OFFLINE_ENABLED) {
        return;
    }
    // 'reload' bypasses the HTTP cache so the copy saved here is the current
    // page, not whatever the browser had from an earlier deployment.
    event.waitUntil(
        caches.open(CACHE_NAME).then(function (cache) {
            return cache.add(new Request(OFFLINE_URL, { cache: 'reload' }));
        }).then(function () {
            return self.skipWaiting();
        })
    );
});

self.addEventListener('activate', function (event) {
    event.waitUntil(
        caches.keys().then(function (names) {
            return Promise.all(names.map(function (name) {
                if (name !== CACHE_NAME || !OFFLINE_ENABLED) {
                    return caches.delete(name);
                }
                return null;
            }));
        }).then(function () {
            if (!OFFLINE_ENABLED && self.registration) {
                return self.registration.unregister();
            }
            return self.clients.claim();
        })
    );
});

self.addEventListener('fetch', function (event) {
    if (!OFFLINE_ENABLED) {
        return;
    }
    var request = event.request;
    // Only a GET page navigation may fall back to the offline page. POSTs are
    // never retried from a worker (a login or a saved mark must reach the
    // server or fail visibly), and sub-resources are left to the network.
    if (request.method !== 'GET' || request.mode !== 'navigate') {
        return;
    }
    event.respondWith(
        fetch(request).catch(function () {
            return caches.match(OFFLINE_URL, { cacheName: CACHE_NAME }).then(function (cached) {
                if (cached) {
                    return cached;
                }
                return new Response(
                    '<!doctype html><meta charset="utf-8"><title>No connection</title>' +
                    '<p style="font-family:sans-serif;padding:24px">' +
                    'স্কুল সার্ভারের সঙ্গে সংযোগ নেই। / No connection to the school server.</p>',
                    { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
                );
            });
        })
    );
});
