'use strict';

/*
 * Behavioural tests for static/students/js/sticky_form_actions.js — the bar
 * that pins a long form's Save buttons to the bottom of the screen, so an
 * office user never has to scroll to the end of the page to save.
 *
 * Zero dependencies: node:test + node:vm over a minimal DOM stub that
 * implements exactly the APIs the script uses.
 *
 * Run with:  node --test students/js/*.test.js
 */

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SCRIPT_PATH = path.join(
    __dirname, '..', 'static', 'students', 'js', 'sticky_form_actions.js'
);
const SCRIPT_SOURCE = fs.readFileSync(SCRIPT_PATH, 'utf8');

/* ---- minimal DOM stub -------------------------------------------------- */

function makeClassList(initial = []) {
    const classes = new Set(initial);
    return {
        add: (...names) => names.forEach((n) => classes.add(n)),
        remove: (...names) => names.forEach((n) => classes.delete(n)),
        contains: (name) => classes.has(name),
        toggle: (name, force) => {
            const want = force === undefined ? !classes.has(name) : Boolean(force);
            if (want) classes.add(name);
            else classes.delete(name);
            return want;
        },
    };
}

class Element {
    constructor(tag, attrs = {}) {
        this.tagName = String(tag).toUpperCase();
        this.attributes = { ...attrs };
        const className = this.attributes.class || '';
        this.classList = makeClassList(className.split(/\s+/).filter(Boolean));
        this.children = [];
        this.parent = null;
        this.listeners = Object.create(null);
        this.disabled = false;
        this.innerHTML = '';
        this.textContent = '';
        this.clicks = 0;
    }

    get className() {
        return this.attributes.class || '';
    }

    setAttribute(name, value) {
        this.attributes[name] = String(value);
        if (name === 'class') {
            this.classList = makeClassList(String(value).split(/\s+/).filter(Boolean));
        }
    }

    getAttribute(name) {
        return Object.prototype.hasOwnProperty.call(this.attributes, name)
            ? this.attributes[name] : null;
    }

    appendChild(child) {
        child.parent = this;
        this.children.push(child);
        return child;
    }

    addEventListener(type, handler) {
        (this.listeners[type] = this.listeners[type] || []).push(handler);
    }

    click() {
        this.clicks += 1;
        for (const handler of this.listeners.click || []) handler.call(this, {});
    }

    querySelectorAll(selector) {
        const found = [];
        const matches = (node) => {
            if (String(selector).startsWith('[') && String(selector).endsWith(']')) {
                return node.attributes && Object.prototype.hasOwnProperty.call(
                    node.attributes, String(selector).slice(1, -1),
                );
            }
            if (String(selector).startsWith('.')) {
                return node.classList.contains(String(selector).slice(1));
            }
            return node.tagName === String(selector).toUpperCase();
        };
        const visit = (node) => {
            for (const child of node.children) {
                if (matches(child)) found.push(child);
                visit(child);
            }
        };
        visit(this);
        return found;
    }
}

class Document {
    constructor() {
        // 'loading' keeps the script from self-attaching, so each test can
        // drive attach() itself.
        this.readyState = 'loading';
        this.body = new Element('body');
        this.listeners = Object.create(null);
        this.forms = [];
    }

    createElement(tag) {
        return new Element(tag);
    }

    addEventListener(type, handler) {
        (this.listeners[type] = this.listeners[type] || []).push(handler);
    }

    querySelectorAll(selector) {
        if (selector === 'form[data-sticky-save]') return this.forms;
        const found = [];
        for (const form of this.forms) found.push(...form.querySelectorAll(selector));
        return found;
    }
}

/* A form shaped like the templates: a couple of fields and one or two real
 * save buttons carrying data-sticky-save-button. */
function buildForm({ buttons = 1, hint = null, disabled = false } = {}) {
    const form = new Element('form', { method: 'post', 'data-sticky-save': '' });
    if (hint) form.setAttribute('data-sticky-save-hint', hint);
    form.appendChild(new Element('input', { name: 'name' }));
    const sources = [];
    for (let i = 0; i < buttons; i += 1) {
        const button = new Element('button', {
            type: 'submit',
            class: 'btn btn-navy',
            'data-sticky-save-button': '',
        });
        button.innerHTML = `<i class="bi bi-check"></i>Save ${i + 1}`;
        button.disabled = disabled;
        form.appendChild(button);
        sources.push(button);
    }
    return { form, sources };
}

function attach({ forms = [buildForm()], intersection } = {}) {
    const doc = new Document();
    const built = forms.map((entry) => (entry.form ? entry : { form: entry, sources: []
        .concat(entry.querySelectorAll('[data-sticky-save-button]')) }));
    doc.forms = built.map((entry) => entry.form);
    const observed = [];
    const context = { document: doc };
    if (intersection !== false) {
        context.IntersectionObserver = class {
            constructor(callback) {
                this.callback = callback;
            }
            observe(target) {
                observed.push(target);
            }
            disconnect() {
                this.disconnected = true;
            }
            /* Simulate the browser telling us what is on screen. */
            report(visibility) {
                this.callback(visibility.map(([target, isIntersecting]) => ({
                    target, isIntersecting,
                })));
            }
        };
    }
    vm.createContext(context);
    vm.runInContext(SCRIPT_SOURCE, context, { filename: 'sticky_form_actions.js' });
    const controller = context.StickyFormActions.createController(doc).attach();
    const bars = doc.body.children.filter((node) => node.classList.contains('sticky-form-bar'));
    return { doc, context, api: context.StickyFormActions, controller, bars, observed, built };
}

/* ---- behaviour --------------------------------------------------------- */

test('a marked form gets one bar with a copy of each save button', () => {
    const form = buildForm({ buttons: 2, hint: 'Save when you are done' });
    const { bars } = attach({ forms: [form] });
    assert.equal(bars.length, 1, 'exactly one bar per form');

    const actions = bars[0].children.find((node) => node.classList.contains('sticky-form-bar-actions'));
    assert.equal(actions.children.length, 2, 'both save buttons are mirrored');

    const hint = bars[0].children.find((node) => node.classList.contains('sticky-form-bar-hint'));
    assert.equal(hint.textContent, 'Save when you are done');

    const copy = actions.children[0];
    assert.equal(copy.getAttribute('type'), 'button', 'a copy never submits on its own');
    assert.ok(copy.classList.contains('btn-navy'), 'the real styling is carried over');
    assert.match(copy.innerHTML, /Save 1/, 'the label is carried over');
});

test('a form with no marker is left alone', () => {
    const { bars } = attach({ forms: [] });
    assert.equal(bars.length, 0);
});

test('a form marked for saving but with no save button gets no bar', () => {
    const form = new Element('form', { 'data-sticky-save': '' });
    form.appendChild(new Element('input', { name: 'only-a-field' }));
    const { bars } = attach({ forms: [{ form, sources: [] }] });
    assert.equal(bars.length, 0);
});

test('IntersectionObserver drives the bar in and out', () => {
    const form = buildForm();
    const doc = new Document();
    doc.forms = [form.form];
    const instances = [];
    const context = {
        document: doc,
        IntersectionObserver: class {
            constructor(callback) {
                this.callback = callback;
                this.targets = [];
                instances.push(this);
            }
            observe(target) {
                this.targets.push(target);
            }
            report(isIntersecting) {
                this.callback(this.targets.map((target) => ({ target, isIntersecting })));
            }
        },
    };
    vm.createContext(context);
    vm.runInContext(SCRIPT_SOURCE, context, { filename: 'sticky_form_actions.js' });
    context.StickyFormActions.createController(doc).attach();
    const bar = doc.body.children.find((node) => node.classList.contains('sticky-form-bar'));
    assert.equal(instances.length, 1);

    instances[0].report(false);
    assert.ok(bar.classList.contains('is-visible'), 'scrolled away -> the copy appears');

    instances[0].report(true);
    assert.equal(bar.classList.contains('is-visible'), false, 'buttons in view -> no copy');
});

test('shouldShow is false as soon as one real save button is on screen', () => {
    const { api } = attach({ forms: [] });
    assert.equal(api.shouldShow(0), true, 'nothing visible -> show the bar');
    assert.equal(api.shouldShow(1), false, 'one visible -> no bar');
    assert.equal(api.shouldShow(2), false);
});

test('clicking a copy clicks the real button (name, value and confirm kept)', () => {
    const form = buildForm();
    const { bars } = attach({ forms: [form] });
    const actions = bars[0].children.find((node) => node.classList.contains('sticky-form-bar-actions'));
    actions.children[0].click();
    assert.equal(form.sources[0].clicks, 1, 'the real Save button received the click');
});

test('a disabled Save stays disabled in the copy and cannot be clicked', () => {
    const form = buildForm({ disabled: true });
    const { bars } = attach({ forms: [form] });
    const actions = bars[0].children.find((node) => node.classList.contains('sticky-form-bar-actions'));
    const copy = actions.children[0];
    assert.equal(copy.disabled, true);
    copy.click();
    assert.equal(form.sources[0].clicks, 0);
});

test('the bar is print-hidden and marked on the body for layout spacing', () => {
    const form = buildForm();
    const { doc, bars } = attach({ forms: [form] });
    assert.ok(bars[0].classList.contains('d-print-none'), 'never printed on paper');
    assert.ok(doc.body.classList.contains('has-sticky-form-bar'), 'page reserves room for it');
});

test('attaching twice does not stack a second bar on the same form', () => {
    const form = buildForm();
    const doc = new Document();
    doc.forms = [form.form];
    const context = { document: doc };
    vm.createContext(context);
    vm.runInContext(SCRIPT_SOURCE, context, { filename: 'sticky_form_actions.js' });
    const api = context.StickyFormActions;
    assert.equal(api.createController(doc).attach(), 1);
    assert.equal(api.createController(doc).attach(), 0);
    const bars = doc.body.children.filter((node) => node.classList.contains('sticky-form-bar'));
    assert.equal(bars.length, 1);
});

test('without IntersectionObserver the bar falls back to measuring on scroll', () => {
    const form = buildForm();
    const { bars } = attach({ forms: [form], intersection: false });
    const bar = bars[0];
    // No measurement API in the stub, so the buttons count as off-screen and
    // the bar shows — a short form still hides it once it is measured as on
    // screen in a real browser.
    assert.ok(bar.classList.contains('is-visible'));
});
