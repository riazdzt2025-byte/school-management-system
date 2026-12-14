/*
 * sticky_form_actions.js
 *
 * Pins a copy of a long form's Save buttons to the bottom of the screen, so
 * filing a student, marks sheet, receipt or exam never means scrolling to the
 * end of the page first.
 *
 * The page decides what to mirror; this script only follows the markers:
 *
 *   <form ... data-sticky-save>            a form that may get the bar
 *   ... <button data-sticky-save-button>   the button(s) to copy
 *   data-sticky-save-hint="..."            optional wording next to the buttons
 *
 * Rules the script keeps:
 *
 *   - the bar appears only while the real buttons are off-screen, so a short
 *     form (already fully visible) never grows a floating copy;
 *   - clicking a copy clicks the real button, so its name/value, confirm()
 *     prompt and the browser's own form validation all behave exactly as if
 *     the office user had scrolled down and pressed it;
 *   - the copied buttons stay in sync with their source (a disabled Save stays
 *     disabled) and the bar never prints;
 *   - no marker, no bar: small inline forms (row actions, toggles) are never
 *     touched unless a template marks them.
 *
 * Exposed for the automated tests (node --test students/js/*.test.js):
 *   window.StickyFormActions.shouldShow(sourceVisibleCount)
 *   window.StickyFormActions.createController(document)
 */
(function (globalScope) {
    'use strict';

    var FORM_SELECTOR = 'form[data-sticky-save]';
    var BUTTON_SELECTOR = '[data-sticky-save-button]';
    var BAR_CLASS = 'sticky-form-bar';
    var VISIBLE_CLASS = 'is-visible';
    var BODY_CLASS = 'has-sticky-form-bar';
    var DEFAULT_HINT = 'লিখে ফেলেছেন? নিচে স্ক্রল না করেও সেভ করতে পারবেন।';

    /* The bar is only needed while every real save button is out of view. */
    function shouldShow(sourceVisibleCount) {
        return !sourceVisibleCount || sourceVisibleCount <= 0;
    }

    function textOf(node) {
        if (!node) return '';
        if (typeof node.textContent === 'string') return node.textContent;
        return '';
    }

    function createController(doc) {
        var observer = null;

        function forms() {
            if (!doc || typeof doc.querySelectorAll !== 'function') return [];
            var found = doc.querySelectorAll(FORM_SELECTOR);
            return found ? Array.prototype.slice.call(found) : [];
        }

        function sourceButtons(form) {
            var found = form && typeof form.querySelectorAll === 'function'
                ? form.querySelectorAll(BUTTON_SELECTOR)
                : null;
            return found ? Array.prototype.slice.call(found) : [];
        }

        /* A copy of the real button: same icon and label, click forwarded. */
        function makeCopy(source, bar) {
            var copy = doc.createElement('button');
            copy.setAttribute('type', 'button');
            copy.setAttribute('class', 'btn btn-navy sticky-form-bar-btn '
                + (source.getAttribute('class') || ''));
            if (typeof source.innerHTML === 'string') {
                copy.innerHTML = source.innerHTML;
            } else {
                copy.textContent = textOf(source);
            }
            copy.disabled = source.disabled === true;
            if (source.getAttribute('aria-label') && !copy.getAttribute('aria-label')) {
                copy.setAttribute('aria-label', source.getAttribute('aria-label'));
            }
            copy.addEventListener('click', function () {
                if (source.disabled) return;
                if (typeof source.click === 'function') {
                    source.click();
                    return;
                }
                var form = source.form || (source.closest ? source.closest('form') : null);
                if (form && typeof form.requestSubmit === 'function') {
                    form.requestSubmit(source);
                }
            });
            return copy;
        }

        function buildBar(form, sources) {
            var bar = doc.createElement('div');
            bar.setAttribute('class', BAR_CLASS + ' d-print-none');
            bar.setAttribute('role', 'group');
            bar.setAttribute('aria-label', 'Save actions');

            var hint = doc.createElement('div');
            hint.setAttribute('class', 'sticky-form-bar-hint');
            hint.textContent = form.getAttribute('data-sticky-save-hint') || DEFAULT_HINT;
            bar.appendChild(hint);

            var actions = doc.createElement('div');
            actions.setAttribute('class', 'sticky-form-bar-actions');
            sources.forEach(function (source) {
                actions.appendChild(makeCopy(source, bar));
            });
            bar.appendChild(actions);
            return bar;
        }

        function show(bar) {
            if (!bar) return;
            bar.classList.add(VISIBLE_CLASS);
        }

        function hide(bar) {
            if (!bar) return;
            bar.classList.remove(VISIBLE_CLASS);
        }

        function bindVisibility(bar, sources) {
            var visible = sources.map(function () { return true; });

            function refresh() {
                var count = visible.filter(Boolean).length;
                if (shouldShow(count)) show(bar);
                else hide(bar);
            }

            function fallbackMeasure() {
                visible = sources.map(function (source) {
                    if (typeof source.getBoundingClientRect !== 'function') return false;
                    var rect = source.getBoundingClientRect();
                    if (!rect || typeof rect.top !== 'number') return false;
                    var height = (globalScope && globalScope.innerHeight) || 0;
                    return rect.bottom > 0 && (!height || rect.top < height);
                });
                refresh();
            }

            var Observer = globalScope && globalScope.IntersectionObserver;
            if (typeof Observer === 'function' && sources.length) {
                observer = new Observer(function (entries) {
                    entries.forEach(function (entry) {
                        var index = sources.indexOf(entry.target);
                        if (index !== -1) visible[index] = entry.isIntersecting === true;
                    });
                    refresh();
                });
                sources.forEach(function (source) { observer.observe(source); });
                return;
            }

            /* Very old browsers: measure on scroll instead of observing. */
            fallbackMeasure();
            if (globalScope && typeof globalScope.addEventListener === 'function') {
                globalScope.addEventListener('scroll', fallbackMeasure, { passive: true });
                globalScope.addEventListener('resize', fallbackMeasure);
            }
        }

        function attach() {
            var attached = 0;
            forms().forEach(function (form) {
                var sources = sourceButtons(form);
                if (!sources.length || form.getAttribute('data-sticky-save-ready') === '1') {
                    return;
                }
                form.setAttribute('data-sticky-save-ready', '1');

                var bar = buildBar(form, sources);
                if (doc.body && typeof doc.body.appendChild === 'function') {
                    doc.body.appendChild(bar);
                }
                if (doc.body && doc.body.classList) {
                    doc.body.classList.add(BODY_CLASS);
                }
                bindVisibility(bar, sources);
                attached += 1;
            });
            return attached;
        }

        function detach() {
            if (observer && typeof observer.disconnect === 'function') {
                observer.disconnect();
            }
            observer = null;
        }

        return {
            attach: attach,
            detach: detach,
            sourceButtons: sourceButtons,
        };
    }

    var api = {
        shouldShow: shouldShow,
        createController: createController,
    };

    globalScope.StickyFormActions = api;

    if (typeof document !== 'undefined' && document && typeof document.addEventListener === 'function') {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', function () {
                createController(document).attach();
            });
        } else {
            createController(document).attach();
        }
    }
})(typeof window !== 'undefined' ? window : globalThis);
