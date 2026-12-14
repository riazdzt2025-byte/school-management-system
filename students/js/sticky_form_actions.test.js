'use strict';

/* Top-pinned form actions: node:test + a small DOM stub, no dependencies. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SCRIPT_SOURCE = fs.readFileSync(path.join(
    __dirname, '..', 'static', 'students', 'js', 'sticky_form_actions.js',
), 'utf8');

function makeClassList(initial = []) {
    const classes = new Set(initial);
    return {
        add: (...names) => names.forEach((name) => classes.add(name)),
        remove: (...names) => names.forEach((name) => classes.delete(name)),
        contains: (name) => classes.has(name),
    };
}

function makeStyle() {
    const values = new Map();
    return {
        setProperty: (name, value) => values.set(name, value),
        getPropertyValue: (name) => values.get(name) || '',
        removeProperty: (name) => values.delete(name),
    };
}

class Element {
    constructor(tag, attrs = {}) {
        this.tagName = String(tag).toUpperCase();
        this.attributes = { ...attrs };
        this.classList = makeClassList(String(attrs.class || '').split(/\s+/).filter(Boolean));
        this.style = makeStyle();
        this.children = [];
        this.parent = null;
        this.listeners = Object.create(null);
        this.disabled = false;
        this.innerHTML = '';
        this.clicks = 0;
    }

    get innerHTML() { return this.html || ''; }
    set innerHTML(value) { this.html = String(value); this.text = String(value).replace(/<[^>]*>/g, ''); }
    get textContent() { return this.text || ''; }
    set textContent(value) { this.text = String(value); this.html = String(value); }

    setAttribute(name, value) {
        this.attributes[name] = String(value);
        if (name === 'class') this.classList = makeClassList(String(value).split(/\s+/).filter(Boolean));
        if (name === 'disabled') this.disabled = true;
    }

    getAttribute(name) {
        return Object.prototype.hasOwnProperty.call(this.attributes, name) ? this.attributes[name] : null;
    }

    removeAttribute(name) {
        delete this.attributes[name];
        if (name === 'class') this.classList = makeClassList();
        if (name === 'disabled') this.disabled = false;
    }

    appendChild(child) { child.parent = this; this.children.push(child); return child; }
    removeChild(child) {
        this.children = this.children.filter((node) => node !== child);
        child.parent = null;
        return child;
    }

    addEventListener(type, handler) { (this.listeners[type] = this.listeners[type] || []).push(handler); }

    click(options = {}) {
        if (this.disabled) return;
        this.clicks += 1;
        const event = { button: 0, defaultPrevented: false, ...options };
        event.preventDefault = () => { event.defaultPrevented = true; };
        for (const handler of this.listeners.click || []) handler.call(this, event);
        return event;
    }

    getBoundingClientRect() { return this.rect || { top: 0, bottom: 0, height: 0 }; }

    querySelectorAll(selector) {
        const matches = (node) => {
            if (selector === '*') return true;
            if (selector.startsWith('.')) return node.classList.contains(selector.slice(1));
            const attr = selector.match(/^([a-z]*)\[([^\]]+)\]$/i);
            if (attr) return (!attr[1] || node.tagName === attr[1].toUpperCase()) &&
                node.getAttribute(attr[2]) !== null;
            return node.tagName === String(selector).toUpperCase();
        };
        const result = [];
        const visit = (node) => {
            for (const child of node.children) {
                if (matches(child)) result.push(child);
                visit(child);
            }
        };
        visit(this);
        return result;
    }
}

class Document {
    constructor() {
        this.readyState = 'loading';
        this.documentElement = new Element('html');
        this.body = new Element('body');
        this.documentElement.appendChild(this.body);
        this.listeners = Object.create(null);
        this.forms = [];
    }

    createElement(tag) { return new Element(tag); }
    addEventListener(type, handler) { (this.listeners[type] = this.listeners[type] || []).push(handler); }
    querySelectorAll(selector) {
        if (selector === 'form[data-sticky-save]') return this.forms.filter((form) => form.getAttribute('data-sticky-save') !== null);
        return this.body.querySelectorAll(selector);
    }
    querySelector(selector) { return this.body.querySelectorAll(selector)[0] || null; }
}

function button(label = 'Save', attrs = {}) {
    const node = new Element('button', { type: 'submit', class: 'btn btn-navy', 'data-sticky-save-button': '', ...attrs });
    node.innerHTML = label;
    return node;
}

function link(label = 'Cancel', href = '/back/', attrs = {}) {
    const node = new Element('a', { class: 'btn btn-outline-navy', href, ...attrs });
    node.textContent = label;
    return node;
}

function buildForm({ buttons = 1, hint = null, disabled = false, links = [] } = {}) {
    const form = new Element('form', { method: 'post', 'data-sticky-save': '' });
    if (hint) form.setAttribute('data-sticky-save-hint', hint);
    form.appendChild(new Element('input', { name: 'name' }));
    const sources = [];
    for (let i = 0; i < buttons; i += 1) {
        const node = button(`<i class="bi bi-check"></i>Save ${i + 1}`);
        node.disabled = disabled;
        form.appendChild(node);
        sources.push(node);
    }
    for (const node of links) form.appendChild(node);
    return { form, sources, links };
}

function setup({ forms = [buildForm()], resize = false, mutation = false, header = null } = {}) {
    const doc = new Document();
    const built = forms.map((entry) => entry.form ? entry : { form: entry });
    for (const entry of built) { doc.forms.push(entry.form); doc.body.appendChild(entry.form); }
    if (header) doc.body.appendChild(header);
    const resizeInstances = [];
    const mutationInstances = [];
    const windowListeners = {};
    const context = {
        document: doc,
        addEventListener: (type, fn) => { (windowListeners[type] = windowListeners[type] || []).push(fn); },
        removeEventListener: (type, fn) => { windowListeners[type] = (windowListeners[type] || []).filter((item) => item !== fn); },
    };
    if (resize) context.ResizeObserver = class {
        constructor(callback) { this.callback = callback; this.targets = []; resizeInstances.push(this); }
        observe(target) { this.targets.push(target); }
        disconnect() { this.disconnected = true; }
        report() { this.callback(); }
    };
    if (mutation) context.MutationObserver = class {
        constructor(callback) { this.callback = callback; this.targets = []; mutationInstances.push(this); }
        observe(target) { this.targets.push(target); }
        disconnect() { this.disconnected = true; }
        report() { this.callback(); }
    };
    vm.createContext(context);
    vm.runInContext(SCRIPT_SOURCE, context, { filename: 'sticky_form_actions.js' });
    const controller = context.StickyFormActions.createController(doc);
    return { doc, context, controller, resizeInstances, mutationInstances, windowListeners, built };
}

function barsOf(doc) { return doc.body.children.filter((node) => node.classList.contains('sticky-form-bar')); }
function actionsOf(bar) { return bar.children.find((node) => node.classList.contains('sticky-form-bar-actions')).children; }


test('a marked form immediately gets one top bar with each button in order', () => {
    const form = buildForm({ buttons: 2, hint: 'Save when you are done' });
    const { controller, doc } = setup({ forms: [form] });
    assert.equal(controller.attach(), 1);
    const bars = barsOf(doc);
    assert.equal(bars.length, 1);
    assert.ok(bars[0].classList.contains('is-visible'));
    assert.ok(bars[0].classList.contains('d-print-none'));
    assert.equal(bars[0].getAttribute('role'), 'group');
    assert.match(bars[0].getAttribute('aria-label'), /navigation/i);
    const actions = actionsOf(bars[0]);
    assert.equal(actions.length, 2);
    assert.equal(actions[0].getAttribute('type'), 'button');
    assert.ok(actions[0].classList.contains('btn-navy'));
    assert.match(actions[0].innerHTML, /Save 1/);
    assert.match(actions[1].innerHTML, /Save 2/);
    assert.equal(bars[0].children[0].textContent, 'Save when you are done');
    assert.ok(doc.body.classList.contains('has-sticky-form-bar'));
    assert.ok(doc.documentElement.classList.contains('has-sticky-form-bar'));
});

test('unmarked forms and marked forms without buttons get no toolbar', () => {
    const unmarked = new Element('form', {});
    unmarked.appendChild(button());
    const empty = new Element('form', { 'data-sticky-save': '' });
    empty.appendChild(link('Only link', '/go/', { 'data-sticky-save-link': '' }));
    const { controller, doc } = setup({ forms: [unmarked, empty] });
    assert.equal(controller.attach(), 0);
    assert.equal(barsOf(doc).length, 0);
    assert.equal(doc.body.classList.contains('has-sticky-form-bar'), false);
});

test('the bar stays visible independently of the position of the originals', () => {
    const form = buildForm();
    const { controller, doc, context } = setup({ forms: [form] });
    controller.attach();
    const bar = barsOf(doc)[0];
    form.sources[0].rect = { top: 100, bottom: 140, height: 40 };
    assert.ok(bar.classList.contains('is-visible'));
    form.sources[0].rect = { top: 1200, bottom: 1240, height: 40 };
    assert.ok(bar.classList.contains('is-visible'));
    assert.equal(context.StickyFormActions.shouldShow(0), false);
    assert.equal(context.StickyFormActions.shouldShow(1), true);
});

test('the originals are hidden only after attachment, including action-only wrappers', () => {
    const form = new Element('form', { 'data-sticky-save': '' });
    const group = new Element('div', { class: 'form-actions' });
    const save = button();
    const cancel = link();
    group.appendChild(save);
    group.appendChild(cancel);
    form.appendChild(group);
    const { controller } = setup({ forms: [form] });
    assert.equal(form.classList.contains('sticky-form-actions-ready'), false);
    controller.attach();
    assert.ok(form.classList.contains('sticky-form-actions-ready'));
    assert.ok(group.classList.contains('sticky-form-original-actions'));
    assert.ok(save.classList.contains('sticky-form-original-control'));
    assert.ok(cancel.classList.contains('sticky-form-original-control'));
});

test('a wrapper with other content is not hidden', () => {
    const form = new Element('form', { 'data-sticky-save': '' });
    const group = new Element('div');
    group.appendChild(button());
    group.appendChild(new Element('p'));
    form.appendChild(group);
    const { controller } = setup({ forms: [form] });
    controller.attach();
    assert.equal(group.classList.contains('sticky-form-original-actions'), false);
});

test('copying a Save forwards clicks to the original and preserves name, value and handlers', () => {
    const form = buildForm();
    const source = form.sources[0];
    source.setAttribute('name', 'save_add_another');
    source.setAttribute('value', '1');
    let handler = 0;
    source.addEventListener('click', () => { handler += 1; });
    const { controller, doc } = setup({ forms: [form] });
    controller.attach();
    actionsOf(barsOf(doc)[0])[0].click();
    assert.equal(source.clicks, 1);
    assert.equal(handler, 1);
    assert.equal(source.getAttribute('name'), 'save_add_another');
    assert.equal(source.getAttribute('value'), '1');
});

test('a copy uses requestSubmit when an original lacks click()', () => {
    const form = buildForm();
    const source = form.sources[0];
    source.click = undefined;
    let submitted = null;
    form.form.requestSubmit = (node) => { submitted = node; };
    source.form = form.form;
    const { controller, doc } = setup({ forms: [form] });
    controller.attach();
    actionsOf(barsOf(doc)[0])[0].click();
    assert.equal(submitted, source);
});

test('initial and dynamically disabled Save buttons stay disabled in the copy', () => {
    const form = buildForm({ disabled: true });
    const source = form.sources[0];
    const { controller, doc, mutationInstances } = setup({ forms: [form], mutation: true });
    controller.attach();
    const copy = actionsOf(barsOf(doc)[0])[0];
    assert.equal(copy.disabled, true);
    copy.click();
    assert.equal(source.clicks, 0);
    source.disabled = false;
    mutationInstances[0].report();
    assert.equal(copy.disabled, false);
    copy.click();
    assert.equal(source.clicks, 1);
    source.disabled = true;
    mutationInstances[0].report();
    assert.equal(copy.disabled, true);
});

test('explicit and adjacent navigation links are real anchors and forward normal clicks', () => {
    const explicit = link('Back to Subjects', '/subjects/?group=SCI', { 'data-sticky-save-link': '', target: '_blank', 'aria-label': 'Subjects' });
    const adjacent = link('Exam List', '/exams/');
    const form = buildForm({ links: [explicit, adjacent] });
    const { controller, doc } = setup({ forms: [form] });
    controller.attach();
    const actions = actionsOf(barsOf(doc)[0]);
    assert.equal(actions.length, 3);
    assert.equal(actions[1].tagName, 'A');
    assert.equal(actions[1].getAttribute('href'), '/subjects/?group=SCI');
    assert.equal(actions[1].getAttribute('target'), '_blank');
    assert.equal(actions[1].getAttribute('rel'), 'noopener');
    assert.equal(actions[1].getAttribute('aria-label'), 'Subjects');
    assert.equal(actions[1].getAttribute('type'), null);
    assert.equal(actions[2].getAttribute('href'), '/exams/');
    assert.ok(adjacent.classList.contains('sticky-form-original-control'));
    const normal = actions[2].click();
    assert.equal(normal.defaultPrevented, true);
    assert.equal(adjacent.clicks, 1);
    const modified = actions[2].click({ ctrlKey: true });
    assert.equal(modified.defaultPrevented, false, 'Ctrl-click uses the native copied href');
    assert.equal(adjacent.clicks, 1);
});

test('unrelated links are not copied, while explicitly marked non-adjacent links are', () => {
    const form = new Element('form', { 'data-sticky-save': '' });
    form.appendChild(link('Field help', '/help/'));
    form.appendChild(button());
    form.appendChild(new Element('p'));
    form.appendChild(link('Not an action', '/other/'));
    form.appendChild(link('Explicit', '/explicit/', { 'data-sticky-save-link': '' }));
    const { controller, doc } = setup({ forms: [form] });
    controller.attach();
    const actions = actionsOf(barsOf(doc)[0]);
    assert.equal(actions.length, 2);
    assert.equal(actions[1].getAttribute('href'), '/explicit/');
});

test('copies strip old bottom margins and retain the real button variant', () => {
    const form = buildForm();
    form.sources[0].setAttribute('class', 'btn btn-danger mt-3');
    const { controller, doc } = setup({ forms: [form] });
    controller.attach();
    const copy = actionsOf(barsOf(doc)[0])[0];
    assert.ok(copy.classList.contains('btn-danger'));
    assert.equal(copy.classList.contains('btn-navy'), false);
    assert.equal(copy.classList.contains('mt-3'), false);
});

test('height measurement accounts for wrapping and the sticky page header', () => {
    const form = buildForm();
    const header = new Element('div', { class: 'page-header' });
    header.rect = { height: 55 };
    const { controller, doc, resizeInstances, windowListeners } = setup({ forms: [form], resize: true, header });
    controller.attach();
    const bar = barsOf(doc)[0];
    bar.rect = { height: 76 };
    resizeInstances[0].report();
    assert.equal(doc.documentElement.style.getPropertyValue('--sticky-form-bar-height'), '76px');
    assert.equal(doc.documentElement.style.getPropertyValue('--sticky-page-header-height'), '55px');
    assert.equal(resizeInstances[0].targets.length, 2);
    bar.rect = { height: 112 };
    windowListeners.resize[0]();
    assert.equal(doc.documentElement.style.getPropertyValue('--sticky-form-bar-height'), '112px');
});

test('multiple forms stack their top bars instead of covering each other', () => {
    const first = buildForm();
    const second = buildForm();
    const { controller, doc } = setup({ forms: [first, second] });
    controller.attach();
    const bars = barsOf(doc);
    assert.equal(bars.length, 2);
    bars[0].rect = { height: 64 };
    bars[1].rect = { height: 84 };
    controller.measure();
    assert.equal(bars[0].style.getPropertyValue('--sticky-form-bar-offset'), '0px');
    assert.equal(bars[1].style.getPropertyValue('--sticky-form-bar-offset'), '64px');
    assert.equal(doc.documentElement.style.getPropertyValue('--sticky-form-bar-height'), '148px');
});

test('attaching twice is idempotent and detach restores originals and layout', () => {
    const form = buildForm();
    const { controller, doc, resizeInstances, mutationInstances, windowListeners } = setup({ forms: [form], resize: true, mutation: true });
    assert.equal(controller.attach(), 1);
    assert.equal(controller.attach(), 0);
    assert.equal(barsOf(doc).length, 1);
    controller.detach();
    assert.equal(barsOf(doc).length, 0);
    assert.equal(form.form.getAttribute('data-sticky-save-ready'), null);
    assert.equal(form.form.classList.contains('sticky-form-actions-ready'), false);
    assert.equal(form.sources[0].classList.contains('sticky-form-original-control'), false);
    assert.equal(doc.body.classList.contains('has-sticky-form-bar'), false);
    assert.equal(doc.documentElement.style.getPropertyValue('--sticky-form-bar-height'), '');
    assert.equal(resizeInstances[0].disconnected, true);
    assert.equal(mutationInstances[0].disconnected, true);
    assert.equal(windowListeners.resize.length, 0);
    assert.equal(controller.attach(), 1);
});

test('DOMContentLoaded also installs the toolbar without a manual attach', () => {
    const form = buildForm();
    const { doc } = setup({ forms: [form] });
    assert.equal(barsOf(doc).length, 0);
    for (const listener of doc.listeners.DOMContentLoaded || []) listener();
    assert.equal(barsOf(doc).length, 1);
});
