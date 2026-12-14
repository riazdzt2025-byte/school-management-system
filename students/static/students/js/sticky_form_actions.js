/*
 * sticky_form_actions.js
 *
 * A top-pinned copy of a long form's actions. The real controls stay in the
 * form as a no-JavaScript fallback; the copy forwards clicks so name/value,
 * confirm() and native validation keep working. Marked navigation links are
 * real anchors so open-in-new-tab and their original destinations still work.
 *
 *   <form ... data-sticky-save>             a form that gets the bar
 *   <button data-sticky-save-button>        a button to copy
 *   <a data-sticky-save-link>               a navigation link to copy
 *   data-sticky-save-hint="..."             optional wording next to the actions
 *
 * Unmarked inline forms are untouched. The toolbar is always available on a
 * marked form, never prints, and the originals are hidden only on screen when
 * JavaScript has installed the toolbar. It measures its own height so wrapped
 * phone actions, the sticky page header and keyboard scrolling never overlap.
 *
 * Exposed for node --test students/js/*.test.js:
 *   window.StickyFormActions.shouldShow(sourceCount)
 *   window.StickyFormActions.createController(document)
 */
(function (globalScope) {
    'use strict';

    var FORM_SELECTOR = 'form[data-sticky-save]';
    var BUTTON_SELECTOR = '[data-sticky-save-button]';
    var LINK_SELECTOR = 'a[data-sticky-save-link]';
    var BAR_CLASS = 'sticky-form-bar';
    var VISIBLE_CLASS = 'is-visible';
    var BODY_CLASS = 'has-sticky-form-bar';
    var READY_CLASS = 'sticky-form-actions-ready';
    var ORIGINAL_GROUP_CLASS = 'sticky-form-original-actions';
    var ORIGINAL_CONTROL_CLASS = 'sticky-form-original-control';
    var DEFAULT_HINT = 'লিখে ফেলেছেন? উপরের এই বার থেকেই সেভ বা অন্য পেজে যেতে পারবেন।';

    function list(node, selector) {
        var found = node && typeof node.querySelectorAll === 'function'
            ? node.querySelectorAll(selector) : null;
        return found ? Array.prototype.slice.call(found) : [];
    }

    function textOf(node) {
        return node && typeof node.textContent === 'string' ? node.textContent : '';
    }

    function parentOf(node) {
        return node && (node.parentElement || node.parentNode || node.parent);
    }

    function childrenOf(node) {
        if (!node) return [];
        if (node.children) return Array.prototype.slice.call(node.children);
        return node.childNodes ? Array.prototype.slice.call(node.childNodes).filter(function (child) {
            return child.nodeType === 1;
        }) : [];
    }

    function isButton(node) {
        return node && typeof node.getAttribute === 'function' && node.getAttribute('data-sticky-save-button') !== null;
    }

    function isActionLink(node) {
        return node && String(node.tagName).toLowerCase() === 'a' && node.classList &&
            node.classList.contains('btn') && node.getAttribute('href');
    }

    function unique(nodes) {
        return nodes.filter(function (node, index) { return nodes.indexOf(node) === index; });
    }

    function shouldShow(sourceCount) {
        return sourceCount > 0;
    }

    function sourceButtons(form) {
        return list(form, BUTTON_SELECTOR);
    }

    function sourceLinks(form, buttons) {
        var links = list(form, LINK_SELECTOR);
        // Adjacent footer links (e.g. Cancel, Back to Subjects) are also useful
        // on future forms that only opt in their button. Explicit markers are
        // still available for links elsewhere inside the form.
        buttons.forEach(function (button) {
            var parent = parentOf(button);
            var siblings = childrenOf(parent);
            var index = siblings.indexOf(button);
            if (index < 0) return;
            for (var i = index + 1; i < siblings.length; i += 1) {
                var sibling = siblings[i];
                if (isButton(sibling)) continue;
                if (isActionLink(sibling)) {
                    if (links.indexOf(sibling) === -1) links.push(sibling);
                    continue;
                }
                break;
            }
        });
        return links;
    }

    /* Keep the source button's variant but not its old bottom margin. */
    function actionClasses(source) {
        var names = String(source.getAttribute('class') || '').split(/\s+/).filter(function (name) {
            return name && name !== 'btn' && name !== 'sticky-form-bar-btn' && name !== ORIGINAL_CONTROL_CLASS &&
                !/^m[trblxyse]?-(?:(?:sm|md|lg|xl|xxl)-)?(?:[0-5]|auto)$/.test(name);
        });
        return 'btn sticky-form-bar-btn' + (names.length ? ' ' + names.join(' ') : '');
    }

    function copyAttribute(source, copy, name) {
        var value = source.getAttribute(name);
        if (value !== null && value !== undefined) copy.setAttribute(name, value);
        else if (typeof copy.removeAttribute === 'function') copy.removeAttribute(name);
    }

    function copyContent(source, copy) {
        if (typeof source.innerHTML === 'string') copy.innerHTML = source.innerHTML;
        else copy.textContent = textOf(source);
    }

    function syncCopy(source, copy) {
        copy.setAttribute('class', actionClasses(source));
        copyContent(source, copy);
        copyAttribute(source, copy, 'aria-label');
        copyAttribute(source, copy, 'title');
        if (isButton(source)) {
            copy.disabled = source.disabled === true;
        } else {
            copyAttribute(source, copy, 'href');
            copyAttribute(source, copy, 'target');
            copyAttribute(source, copy, 'rel');
            copyAttribute(source, copy, 'download');
            copyAttribute(source, copy, 'aria-current');
            if (copy.getAttribute('target') === '_blank' && !copy.getAttribute('rel')) {
                copy.setAttribute('rel', 'noopener');
            }
        }
    }

    function modifiedClick(event) {
        return event && (event.button > 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);
    }

    function clickSource(source) {
        if (typeof source.click === 'function') {
            source.click();
            return;
        }
        var form = source.form || (source.closest ? source.closest('form') : null);
        if (form && typeof form.requestSubmit === 'function') form.requestSubmit(source);
    }

    function makeCopy(source, doc) {
        var button = isButton(source);
        var copy = doc.createElement(button ? 'button' : 'a');
        if (button) copy.setAttribute('type', 'button');
        syncCopy(source, copy);
        copy.addEventListener('click', function (event) {
            if (button) {
                if (source.disabled) return;
                clickSource(source);
            } else if (!modifiedClick(event)) {
                // Forward normal clicks to the original (including any inline
                // handlers); modifier clicks use the copied href natively.
                if (event && typeof event.preventDefault === 'function') event.preventDefault();
                clickSource(source);
            }
        });
        return copy;
    }

    function groupHasOnlyActions(parent, actions) {
        if (!parent || String(parent.tagName).toLowerCase() !== 'div') return false;
        var children = childrenOf(parent);
        if (!children.length || !children.every(function (child) { return actions.indexOf(child) !== -1; })) return false;
        var nodes = parent.childNodes ? Array.prototype.slice.call(parent.childNodes) : [];
        return nodes.every(function (node) {
            return node.nodeType !== 3 || !String(node.nodeValue || '').trim();
        });
    }

    function buildBar(form, actions, doc) {
        var bar = doc.createElement('div');
        bar.setAttribute('class', BAR_CLASS + ' d-print-none');
        bar.setAttribute('role', 'group');
        bar.setAttribute('aria-label', 'Save and navigation actions');

        var hint = doc.createElement('div');
        hint.setAttribute('class', 'sticky-form-bar-hint');
        hint.textContent = form.getAttribute('data-sticky-save-hint') || DEFAULT_HINT;
        bar.appendChild(hint);

        var controls = doc.createElement('div');
        controls.setAttribute('class', 'sticky-form-bar-actions');
        var pairs = actions.map(function (source) {
            var copy = makeCopy(source, doc);
            controls.appendChild(copy);
            return { source: source, copy: copy };
        });
        bar.appendChild(controls);
        return { bar: bar, pairs: pairs };
    }

    function heightOf(node) {
        if (!node) return 0;
        if (typeof node.getBoundingClientRect === 'function') {
            var rect = node.getBoundingClientRect();
            if (rect && typeof rect.height === 'number' && rect.height > 0) return rect.height;
        }
        return typeof node.offsetHeight === 'number' ? node.offsetHeight : 0;
    }

    function createController(doc) {
        var entries = [];
        var resizeObserver = null;
        var mutationObserver = null;
        var listening = false;
        var root = doc && (doc.documentElement || doc.body);

        function setHeight(name, height) {
            if (root && root.style && typeof root.style.setProperty === 'function') {
                root.style.setProperty(name, Math.ceil(height) + 'px');
            }
        }

        function measure() {
            var total = 0;
            entries.forEach(function (entry) {
                var height = Math.ceil(heightOf(entry.bar));
                if (entry.bar.style && typeof entry.bar.style.setProperty === 'function') {
                    entry.bar.style.setProperty('--sticky-form-bar-offset', total + 'px');
                }
                total += height;
            });
            if (total) setHeight('--sticky-form-bar-height', total);
            var header = doc && typeof doc.querySelector === 'function' ? doc.querySelector('.page-header') : null;
            if (header) setHeight('--sticky-page-header-height', heightOf(header));
        }

        function sync() {
            entries.forEach(function (entry) {
                entry.pairs.forEach(function (pair) { syncCopy(pair.source, pair.copy); });
            });
        }

        function observe() {
            var Resize = globalScope && globalScope.ResizeObserver;
            if (typeof Resize === 'function' && !resizeObserver) {
                resizeObserver = new Resize(measure);
                entries.forEach(function (entry) { resizeObserver.observe(entry.bar); });
                var header = doc && typeof doc.querySelector === 'function' ? doc.querySelector('.page-header') : null;
                if (header) resizeObserver.observe(header);
            }
            var Mutation = globalScope && globalScope.MutationObserver;
            if (typeof Mutation === 'function' && !mutationObserver) {
                mutationObserver = new Mutation(sync);
                entries.forEach(function (entry) {
                    entry.pairs.forEach(function (pair) {
                        mutationObserver.observe(pair.source, {
                            attributes: true, attributeFilter: ['disabled', 'class', 'aria-label', 'title', 'href', 'target', 'rel', 'download', 'aria-current'],
                            childList: true, subtree: true, characterData: true,
                        });
                    });
                });
            }
            if (globalScope && typeof globalScope.addEventListener === 'function' && !listening) {
                globalScope.addEventListener('resize', measure);
                listening = true;
            }
        }

        function attach() {
            var attached = 0;
            list(doc, FORM_SELECTOR).forEach(function (form) {
                var buttons = sourceButtons(form);
                if (!shouldShow(buttons.length) || form.getAttribute('data-sticky-save-ready') === '1') return;
                var actions = unique(buttons.concat(sourceLinks(form, buttons)));
                // DOM order matters when links are explicitly placed between buttons.
                var ordered = list(form, '*');
                if (ordered.length) {
                    actions = unique(ordered.filter(function (node) { return actions.indexOf(node) !== -1; }).concat(actions));
                }
                var built = buildBar(form, actions, doc);
                if (!doc.body || typeof doc.body.appendChild !== 'function') return;
                form.setAttribute('data-sticky-save-ready', '1');
                if (form.classList) form.classList.add(READY_CLASS);
                var groups = unique(actions.map(parentOf)).filter(function (parent) { return groupHasOnlyActions(parent, actions); });
                actions.forEach(function (source) { if (source.classList) source.classList.add(ORIGINAL_CONTROL_CLASS); });
                groups.forEach(function (parent) { if (parent.classList) parent.classList.add(ORIGINAL_GROUP_CLASS); });
                built.bar.classList.add(VISIBLE_CLASS);
                doc.body.appendChild(built.bar);
                if (doc.body.classList) doc.body.classList.add(BODY_CLASS);
                if (root && root.classList) root.classList.add(BODY_CLASS);
                entries.push({ form: form, bar: built.bar, pairs: built.pairs, groups: groups });
                attached += 1;
            });
            if (attached) {
                measure();
                observe();
            }
            return attached;
        }

        function detach() {
            if (resizeObserver && typeof resizeObserver.disconnect === 'function') resizeObserver.disconnect();
            if (mutationObserver && typeof mutationObserver.disconnect === 'function') mutationObserver.disconnect();
            if (listening && typeof globalScope.removeEventListener === 'function') globalScope.removeEventListener('resize', measure);
            entries.forEach(function (entry) {
                if (entry.form.classList) entry.form.classList.remove(READY_CLASS);
                if (typeof entry.form.removeAttribute === 'function') entry.form.removeAttribute('data-sticky-save-ready');
                entry.pairs.forEach(function (pair) { if (pair.source.classList) pair.source.classList.remove(ORIGINAL_CONTROL_CLASS); });
                entry.groups.forEach(function (group) { if (group.classList) group.classList.remove(ORIGINAL_GROUP_CLASS); });
                var parent = parentOf(entry.bar);
                if (parent && typeof parent.removeChild === 'function') parent.removeChild(entry.bar);
            });
            if (entries.length) {
                if (doc.body && doc.body.classList) doc.body.classList.remove(BODY_CLASS);
                if (root && root.classList) root.classList.remove(BODY_CLASS);
                if (root && root.style && typeof root.style.removeProperty === 'function') {
                    root.style.removeProperty('--sticky-form-bar-height');
                    root.style.removeProperty('--sticky-page-header-height');
                }
            }
            entries = [];
            resizeObserver = null;
            mutationObserver = null;
            listening = false;
        }

        return { attach: attach, detach: detach, sourceButtons: sourceButtons, measure: measure };
    }

    globalScope.StickyFormActions = { shouldShow: shouldShow, createController: createController };

    if (typeof document !== 'undefined' && document && typeof document.addEventListener === 'function') {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', function () { createController(document).attach(); });
        } else {
            createController(document).attach();
        }
    }
})(typeof window !== 'undefined' ? window : globalThis);
