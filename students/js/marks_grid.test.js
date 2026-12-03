'use strict';

/*
 * Behavioural tests for static/students/js/marks_grid.js — the decimal mark
 * boxes (Bengali digits, comma separator, two decimal places) and the
 * spreadsheet-style Enter / Shift+Enter / Arrow key movement on the
 * enter-marks table.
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

const SCRIPT_PATH = path.join(__dirname, '..', 'static', 'students', 'js', 'marks_grid.js');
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
    constructor(tag, attrs = {}, children = []) {
        this.tagName = String(tag).toUpperCase();
        this.attributes = { ...attrs };
        this.classList = makeClassList(
            this.attributes.class ? String(this.attributes.class).split(/\s+/).filter(Boolean) : [],
        );
        this.children = [];
        this.parent = null;
        this.listeners = Object.create(null);
        this.value = Object.prototype.hasOwnProperty.call(this.attributes, 'value')
            ? String(this.attributes.value)
            : '';
        this.textContent = '';
        this.cellIndex = -1;
        this.focused = false;
        for (const child of children) this.appendChild(child);
    }

    setAttribute(name, value) {
        this.attributes[name] = String(value);
    }

    getAttribute(name) {
        return Object.prototype.hasOwnProperty.call(this.attributes, name) ? this.attributes[name] : null;
    }

    hasAttribute(name) {
        return Object.prototype.hasOwnProperty.call(this.attributes, name);
    }

    appendChild(child) {
        child.parent = this;
        if (child.tagName === 'TD' || child.tagName === 'TH') {
            child.cellIndex = this.children.filter((c) => c.tagName === 'TD' || c.tagName === 'TH').length;
        }
        this.children.push(child);
        return child;
    }

    addEventListener(type, handler) {
        (this.listeners[type] = this.listeners[type] || []).push(handler);
    }

    focus() {
        this.focused = true;
    }

    select() {
        this.selected = true;
    }

    emit(type, extra = {}, bubble = true) {
        const event = { defaultPrevented: false, ...extra };
        if (!event.target) event.target = this;
        if (!event.preventDefault) {
            event.preventDefault = () => { event.defaultPrevented = true; };
        }
        for (const handler of this.listeners[type] || []) handler.call(this, event);
        // A real DOM bubbles keydown/focusout/input up to the table, which is
        // where the controller listens.
        if (bubble && this.parent) (this.parent.emit)(type, event, true);
        return event;
    }

    matches(selector) {
        for (const part of String(selector).split(',')) {
            const simple = part.trim();
            if (simple.startsWith('.') && this.classList.contains(simple.slice(1))) return true;
            if (simple.startsWith('[') && simple.endsWith(']')
                && this.hasAttribute(simple.slice(1, -1))) return true;
            if (simple && this.tagName === simple.toUpperCase()) return true;
        }
        return false;
    }

    closest(selector) {
        let node = this;
        while (node) {
            if (node.matches && node.matches(selector)) return node;
            node = node.parent;
        }
        return null;
    }

    querySelectorAll(selector) {
        const found = [];
        const visit = (node) => {
            for (const child of node.children) {
                if (child.matches && child.matches(selector)) found.push(child);
                visit(child);
            }
        };
        visit(this);
        return found;
    }

    querySelector(selector) {
        return this.querySelectorAll(selector)[0] || null;
    }
}

/* `form` stands in for the enclosing form; a submit event fired on it runs the
   controller's handler exactly the way the browser would. */
function makeDocument(root) {
    const listeners = Object.create(null);
    return {
        readyState: 'complete',
        addEventListener(type, handler) {
            (listeners[type] = listeners[type] || []).push(handler);
        },
        emit(type, extra = {}) {
            const event = { defaultPrevented: false, ...extra };
            event.preventDefault = event.preventDefault || (() => { event.defaultPrevented = true; });
            for (const handler of listeners[type] || []) handler(event);
            return event;
        },
        querySelectorAll(selector) {
            return root.querySelectorAll(selector);
        },
        querySelector(selector) {
            return root.querySelectorAll(selector)[0] || null;
        },
    };
}

/*
 * A marks-entry page shaped like the template: a form holding an errors box
 * and a table with one row per student and one column per paper part.
 * `parts` are the per-part maxima, so [60, 40] gives two columns.
 */
function buildMarksGrid({ students = 3, parts = [60, 40] } = {}) {
    const form = new Element('form', { method: 'post' });
    const errors = new Element('div', { 'data-marks-grid-errors': '' });
    form.appendChild(errors);

    const table = new Element('table', { 'data-marks-grid': '' });
    const tbody = new Element('tbody');
    table.appendChild(tbody);
    form.appendChild(table);

    const cells = [];
    for (let s = 0; s < students; s += 1) {
        const row = new Element('tr');
        // Roll / student id / name columns come before the mark columns, so a
        // cellIndex gap must not break the column mapping.
        row.appendChild(new Element('td'));
        row.appendChild(new Element('td'));
        row.appendChild(new Element('td'));
        const rowInputs = [];
        parts.forEach((max, p) => {
            const td = new Element('td');
            const input = new Element('input', {
                type: 'text',
                inputmode: 'decimal',
                'data-mark-input': '',
                'data-mark-max': String(max),
                'data-mark-label': `Part ${p + 1} mark for Student ${s + 1}`,
                name: `p${p}_${s + 1}`,
                value: '',
            });
            td.appendChild(input);
            row.appendChild(td);
            rowInputs.push(input);
        });
        tbody.appendChild(row);
        cells.push(rowInputs);
    }

    return { document: makeDocument(form), form, table, errors, cells };
}

function loadScript(document) {
    const context = vm.createContext({ document });
    vm.runInContext(SCRIPT_SOURCE, context, { filename: 'marks_grid.js' });
    return context.MarksGrid;
}

/* Load the script and attach its listeners to the stub document. */
function attachGrid(options) {
    const built = buildMarksGrid(options);
    const api = loadScript(built.document);
    const controller = api.createController(built.document).attach();
    return { ...built, api, controller };
}

function press(input, key, extra = {}) {
    return input.emit('keydown', { key, ...extra });
}

/* ---- text normalisation ------------------------------------------------- */

test('Bengali digits are read as Arabic numerals', (t) => {
    const { validateMarkText, normalizeMarkText } = loadScript(makeDocument(new Element('div')));
    for (const [raw, expected] of [
        ['৭৫', '75'],
        ['০', '0'],
        ['৭৫.৫', '75.5'],
        ['০১২৩৪৫৬৭৮৯', '0123456789'],
    ]) {
        t.assert.equal(normalizeMarkText(raw), expected, `${raw} -> ${expected}`);
    }
    // Every Bengali digit is mapped, even in one long run.
    t.assert.equal(validateMarkText('০১২৩৪৫৬৭৮৯', '').ok, true, 'each digit is recognised');
});

test('a comma works as the decimal separator', (t) => {
    const { validateMarkText } = loadScript(makeDocument(new Element('div')));
    t.assert.equal(validateMarkText('75,5', 100).value, '75.5');
    t.assert.equal(validateMarkText('৭৫,৫', 100).value, '75.5', 'Bengali digits plus comma');
    t.assert.equal(validateMarkText('75,5', 100).ok, true);
});

test('blank boxes are empty and never an error', (t) => {
    const { validateMarkText } = loadScript(makeDocument(new Element('div')));
    for (const raw of ['', '   ', null, undefined]) {
        const result = validateMarkText(raw, 100);
        t.assert.equal(result.empty, true, `${JSON.stringify(raw)} is empty`);
        t.assert.equal(result.ok, true, 'a blank box does not block the save');
        t.assert.equal(result.value, '');
    }
});

test('at most two decimal places are accepted', (t) => {
    const { validateMarkText } = loadScript(makeDocument(new Element('div')));
    for (const raw of ['75.5', '75.55', '0.01', '100.00']) {
        t.assert.equal(validateMarkText(raw, 100).ok, true, `${raw} is allowed`);
    }
    for (const raw of ['75.555', '0.001', '৭৫.৫৫৫']) {
        const result = validateMarkText(raw, 100);
        t.assert.equal(result.ok, false, `${raw} is rejected`);
        t.assert.match(result.error, /2 decimal places/);
    }
});

test('half-typed values are read as whole numbers, not errors', (t) => {
    const { validateMarkText } = loadScript(makeDocument(new Element('div')));
    t.assert.equal(validateMarkText('75.', 100).ok, true);
    t.assert.equal(validateMarkText('75.', 100).value, '75');
    t.assert.equal(validateMarkText('.5', 100).ok, false, 'a leading dot is not a number');
});

test('values outside 0..max are rejected and letters are not numbers', (t) => {
    const { validateMarkText } = loadScript(makeDocument(new Element('div')));
    t.assert.equal(validateMarkText('101', 100).ok, false);
    t.assert.match(validateMarkText('101', 100).error, /between 0 and 100/);
    t.assert.equal(validateMarkText('-1', 100).ok, false);
    t.assert.equal(validateMarkText('100', 100).ok, true, 'the maximum itself is allowed');
    t.assert.equal(validateMarkText('0', 100).ok, true, 'zero is a real mark');
    for (const raw of ['abc', '7a', '1.2.3', 'NaN', 'Infinity', '--1']) {
        const result = validateMarkText(raw, 100);
        t.assert.equal(result.ok, false, `${raw} is not a number`);
        t.assert.match(result.error, /not a number/);
    }
});

test('a missing maximum does not cap the value', (t) => {
    const { validateMarkText } = loadScript(makeDocument(new Element('div')));
    t.assert.equal(validateMarkText('999', '').ok, true);
    t.assert.equal(validateMarkText('999', null).ok, true);
});

/* ---- Enter / arrow navigation ------------------------------------------ */

test('Enter moves down one student in the same column without submitting', (t) => {
    const { cells } = attachGrid();
    const event = press(cells[0][0], 'Enter');

    t.assert.equal(event.defaultPrevented, true, 'the form must never submit on Enter');
    t.assert.equal(cells[1][0].focused, true, 'focus moves to the next student');
    t.assert.equal(cells[0][1].focused, false, 'and not to the next column');
});

test('Enter at the bottom of a column wraps to the top of the next column', (t) => {
    const { cells } = attachGrid({ students: 3 });
    press(cells[2][0], 'Enter');
    t.assert.equal(cells[0][1].focused, true, 'wraps to the first student of the next part');
});

test('Enter in the last column stops instead of jumping back to the top', (t) => {
    const { cells } = attachGrid({ students: 3 });
    const event = press(cells[2][1], 'Enter');
    t.assert.equal(event.defaultPrevented, true);
    t.assert.equal(cells[0][0].focused, false);
    t.assert.equal(cells[2][1].focused, false, 'focus stays put at the end of the grid');
});

test('Shift+Enter moves up, wrapping to the bottom of the previous column', (t) => {
    const { cells } = attachGrid({ students: 3 });
    press(cells[1][0], 'Enter', { shiftKey: true });
    t.assert.equal(cells[0][0].focused, true, 'up one student');

    press(cells[0][0], 'Enter', { shiftKey: true });
    t.assert.equal(cells[0][0].focused, true, 'top of the first column is a dead end');
});

test('Shift+Enter at the top of a column wraps back to the previous column', (t) => {
    const { cells } = attachGrid({ students: 3 });
    cells[1][0].focused = false;
    press(cells[0][1], 'Enter', { shiftKey: true });
    t.assert.equal(cells[2][0].focused, true, 'lands on the last student of the previous part');
});

test('Arrow keys move within the column and stop at its ends', (t) => {
    const { cells } = attachGrid({ students: 3 });
    const down = press(cells[0][0], 'ArrowDown');
    t.assert.equal(down.defaultPrevented, true, 'the page does not scroll');
    t.assert.equal(cells[1][0].focused, true);

    const up = press(cells[1][0], 'ArrowUp');
    t.assert.equal(up.defaultPrevented, true);
    t.assert.equal(cells[0][0].focused, true);

    const edge = press(cells[0][0], 'ArrowUp');
    t.assert.equal(edge.defaultPrevented, false, 'nothing to move to, so the default stands');
    t.assert.equal(cells[2][1].focused, false, 'arrows never wrap');

    const bottom = press(cells[2][0], 'ArrowDown');
    t.assert.equal(bottom.defaultPrevented, false, 'bottom edge is a dead end');
    t.assert.equal(cells[0][1].focused, false, 'and never jumps column');
});

test('modifier keys and other keys leave the box alone', (t) => {
    const { cells } = attachGrid();
    for (const [key, extra] of [
        ['ArrowDown', { ctrlKey: true }],
        ['ArrowUp', { metaKey: true }],
        ['ArrowDown', { altKey: true }],
        ['a', {}],
        ['Tab', {}],
        ['Escape', {}],
    ]) {
        cells[0][0].focused = false;
        const event = press(cells[0][0], key, extra);
        t.assert.equal(event.defaultPrevented, false, `${key} keeps its normal behaviour`);
        t.assert.equal(cells[1][0].focused, false);
    }
});

test('Ctrl+Enter neither submits nor navigates', (t) => {
    const { cells } = attachGrid();
    const event = press(cells[0][0], 'Enter', { ctrlKey: true });
    t.assert.equal(event.defaultPrevented, true, 'Enter still cannot submit the form');
    t.assert.equal(cells[1][0].focused, false);
});

test('keys pressed outside a mark box are ignored', (t) => {
    const { table, form } = attachGrid();
    const event = table.emit('keydown', { key: 'Enter', target: new Element('input') });
    t.assert.equal(event.defaultPrevented, false);
    const formEvent = form.emit('keydown', { key: 'Enter', target: form });
    t.assert.equal(formEvent.defaultPrevented, false);
});

/* ---- submit-time validation ------------------------------------------- */

test('a valid sheet submits and values are rewritten in ASCII', (t) => {
    const { form, cells } = attachGrid();
    cells[0][0].value = '৫৫,৫';
    cells[1][0].value = ' 40 ';
    cells[2][1].value = '০';

    const event = form.emit('submit');

    t.assert.equal(event.defaultPrevented, false, 'a clean sheet is allowed to save');
    t.assert.equal(cells[0][0].value, '55.5', 'Bengali digits and comma are normalised');
    t.assert.equal(cells[1][0].value, '40', 'surrounding spaces are dropped');
    t.assert.equal(cells[2][1].value, '0');
    t.assert.equal(cells[0][0].classList.contains('is-invalid'), false);
});

test('an invalid box blocks the submit, flags the box and shows the error', (t) => {
    const { form, errors, cells } = attachGrid();
    cells[0][0].value = '৫৫';
    cells[1][0].value = '40.555';
    cells[2][1].value = 'abc';

    const event = form.emit('submit');

    t.assert.equal(event.defaultPrevented, true, 'nothing is saved while a box is wrong');
    t.assert.equal(cells[0][0].classList.contains('is-invalid'), false, 'the good box stays clean');
    t.assert.equal(cells[1][0].classList.contains('is-invalid'), true);
    t.assert.equal(cells[2][1].classList.contains('is-invalid'), true);
    t.assert.equal(errors.classList.contains('is-visible'), true, 'the error banner appears');
    t.assert.match(errors.textContent, /Part 1 mark for Student 2 "40\.555" must have at most 2 decimal places\./);
    t.assert.match(errors.textContent, /Part 2 mark for Student 3 "abc" is not a number\./);
    t.assert.equal(cells[1][0].focused, true, 'focus lands on the first problem');
});

test('marks above the part maximum block the submit', (t) => {
    const { form, errors, cells } = attachGrid({ parts: [60] });
    cells[0][0].value = '৬১';

    const event = form.emit('submit');

    t.assert.equal(event.defaultPrevented, true);
    t.assert.match(errors.textContent, /must be between 0 and 60/);
});

test('error reporting is capped so the banner stays readable', (t) => {
    const { form, errors, cells } = attachGrid({ students: 8, parts: [10] });
    for (const row of cells) row[0].value = '99';

    const event = form.emit('submit');

    t.assert.equal(event.defaultPrevented, true);
    t.assert.match(errors.textContent, /3 further mark\(s\) need fixing\./);
});

test('a corrected sheet clears the banner and is allowed through', (t) => {
    const { form, errors, cells } = attachGrid();
    cells[0][0].value = 'abc';
    t.assert.equal(form.emit('submit').defaultPrevented, true);

    cells[0][0].value = '55';
    const second = form.emit('submit');

    t.assert.equal(second.defaultPrevented, false);
    t.assert.equal(errors.classList.contains('is-visible'), false, 'the banner is hidden again');
    t.assert.equal(errors.textContent, '');
    t.assert.equal(cells[0][0].classList.contains('is-invalid'), false);
});

test('a blank sheet saves nothing and is not blocked', (t) => {
    const { form, errors } = attachGrid();
    const event = form.emit('submit');
    t.assert.equal(event.defaultPrevented, false);
    t.assert.equal(errors.classList.contains('is-visible'), false);
});

test('leaving a box tidies a good value and flags a bad one', (t) => {
    const { cells } = attachGrid();
    cells[0][0].value = '৫৫,৫';
    cells[0][0].emit('focusout', { target: cells[0][0] });
    t.assert.equal(cells[0][0].value, '55.5');
    t.assert.equal(cells[0][0].classList.contains('is-invalid'), false);

    cells[1][0].value = 'nope';
    cells[1][0].emit('focusout', { target: cells[1][0] });
    t.assert.equal(cells[1][0].classList.contains('is-invalid'), true);
});

test('typing over a flagged box clears the flag as soon as it is valid', (t) => {
    const { cells } = attachGrid();
    cells[0][0].value = 'abc';
    cells[0][0].emit('focusout', { target: cells[0][0] });
    t.assert.equal(cells[0][0].classList.contains('is-invalid'), true);

    cells[0][0].value = '10';
    cells[0][0].emit('input', { target: cells[0][0] });
    t.assert.equal(cells[0][0].classList.contains('is-invalid'), false);
});

/* ---- hardening -------------------------------------------------------- */

test('missing parts of the page fail safely instead of throwing', (t) => {
    const empty = makeDocument(new Element('div'));
    const api = loadScript(empty);
    const controller = api.createController(empty);
    t.assert.doesNotThrow(() => controller.attach());
    t.assert.deepEqual(controller.inputs(), []);
    t.assert.equal(controller.destination(null, 1, true), null);
    t.assert.equal(controller.handleKeydown(null), false);
    t.assert.equal(controller.handleKeydown({ key: 'Enter' }), false);
    t.assert.equal(controller.handleSubmit(null), true, 'nothing to validate means the save goes ahead');

    const headless = api.createController(null);
    t.assert.doesNotThrow(() => headless.attach());
    t.assert.equal(headless.handleKeydown(null), false);
});

test('navigation survives marks boxes separated by non-mark columns', (t) => {
    const { cells } = attachGrid({ students: 2, parts: [20, 20, 20] });
    press(cells[1][0], 'Enter');
    t.assert.equal(cells[0][1].focused, true, 'column 1 wraps to column 2');
    press(cells[1][1], 'Enter');
    t.assert.equal(cells[0][2].focused, true, 'and on to column 3');
});

test('the API is exported for the page and for these tests', (t) => {
    const api = loadScript(makeDocument(new Element('div')));
    t.assert.ok(api, 'window.MarksGrid is exported');
    t.assert.equal(typeof api.normalizeMarkText, 'function');
    t.assert.equal(typeof api.validateMarkText, 'function');
    t.assert.equal(typeof api.createController, 'function');
    t.assert.equal(api.normalizeMarkText(' ৭৫,৫ '), '75.5');
    t.assert.equal(api.normalizeMarkText(null), '');
});
