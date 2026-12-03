/*
 * marks_grid.js
 *
 * Turns the marks-entry table into a spreadsheet-like grid:
 *
 *   - Enter          move down one row in the same column; at the bottom of a
 *                    column wrap round to the top of the next column. Enter
 *                    never submits the form, so a half-filled sheet cannot be
 *                    saved by muscle memory.
 *   - Shift + Enter  move up instead, wrapping to the bottom of the previous
 *                    column.
 *   - Arrow up/down  move within the column, stopping at its ends.
 *
 * Mark boxes are `type="text" inputmode="decimal"` rather than
 * `type="number"`: a numeric input refuses Bengali digits (৭৫.৫) on many
 * mobile keyboards and silently blanks a comma decimal separator (৭৫,৫),
 * which loses marks. Instead this script normalises and validates the text:
 *
 *   - Bengali digits ০-৯ are read as 0-9 and a comma is read as a decimal point
 *   - at most two decimal places are accepted
 *   - the value must sit between 0 and the box's `data-mark-max`
 *   - anything invalid blocks the submit and is reported above the table
 *   - a valid value is written back in plain ASCII, so the server always
 *     receives a number it can parse
 *
 * The server repeats every one of these checks (students/result_utils.py
 * parse_mark_text), so the page works even with JavaScript disabled.
 *
 * Exposed for the automated tests (node --test students/js/*.test.js):
 *   window.MarksGrid.normalizeMarkText(text)
 *   window.MarksGrid.validateMarkText(text, maxValue)
 *   window.MarksGrid.createController(document)
 */
(function (globalScope) {
    'use strict';

    var INPUT_SELECTOR = '[data-mark-input]';
    var GRID_SELECTOR = '[data-marks-grid]';
    var ERRORS_SELECTOR = '[data-marks-grid-errors]';
    var INVALID_CLASS = 'is-invalid';
    var ERRORS_VISIBLE_CLASS = 'is-visible';
    var BENGALI_DIGITS = '০১২৩৪৫৬৭৮৯';
    var ASCII_DIGITS = '0123456789';
    var NUMBER_PATTERN = /^\d+(\.\d*)?$/;
    var MAX_DECIMALS = 2;
    var MAX_REPORTED_ERRORS = 5;

    function toAsciiDigits(text) {
        var out = '';
        for (var i = 0; i < text.length; i++) {
            var ch = text.charAt(i);
            var index = BENGALI_DIGITS.indexOf(ch);
            out += index === -1 ? ch : ASCII_DIGITS.charAt(index);
        }
        return out;
    }

    /* Bengali digits -> ASCII, comma -> decimal point, trimmed. */
    function normalizeMarkText(raw) {
        if (raw === null || raw === undefined) {
            return '';
        }
        var text = toAsciiDigits(String(raw)).trim().replace(/,/g, '.');
        if (text.charAt(text.length - 1) === '.' && text.indexOf('.') === text.length - 1) {
            // "75." is a half-typed "75.5"; read it as the 75 it already means.
            text = text.slice(0, -1);
        }
        return text;
    }

    function parseMax(value) {
        var max = parseFloat(value);
        return isFinite(max) ? max : Infinity;
    }

    /*
     * Validate one box. Returns
     *   { empty, ok, value, error }
     * where `value` is the normalised ASCII text worth saving and `error` is a
     * phrase that reads well after the field label ("... is not a number").
     */
    function validateMarkText(raw, maxValue) {
        var text = normalizeMarkText(raw);
        var max = maxValue === undefined || maxValue === null || maxValue === ''
            ? Infinity
            : parseMax(maxValue);

        if (text === '') {
            // A blank box is not an error: it means the student was not
            // entered for this paper and the row is simply left alone.
            return { empty: true, ok: true, value: '', error: '' };
        }
        if (!NUMBER_PATTERN.test(text)) {
            return { empty: false, ok: false, value: text, error: 'is not a number' };
        }
        var pieces = text.split('.');
        if (pieces.length > 1 && pieces[1].length > MAX_DECIMALS) {
            return {
                empty: false, ok: false, value: text,
                error: 'must have at most ' + MAX_DECIMALS + ' decimal places',
            };
        }
        var number = parseFloat(text);
        if (number < 0 || number > max) {
            return {
                empty: false, ok: false, value: text,
                error: 'must be between 0 and ' + String(max),
            };
        }
        return { empty: false, ok: true, value: text, error: '' };
    }

    function toStringList(nodeList) {
        var list = [];
        if (!nodeList) {
            return list;
        }
        for (var i = 0; i < nodeList.length; i++) {
            list.push(nodeList[i]);
        }
        return list;
    }

    function createController(doc) {
        var document = doc || null;

        function gridElement() {
            if (!document || typeof document.querySelector !== 'function') {
                return null;
            }
            return document.querySelector(GRID_SELECTOR);
        }

        function errorBox() {
            if (!document || typeof document.querySelector !== 'function') {
                return null;
            }
            return document.querySelector(ERRORS_SELECTOR);
        }

        function inputs() {
            var grid = gridElement();
            if (!grid || typeof grid.querySelectorAll !== 'function') {
                return [];
            }
            return toStringList(grid.querySelectorAll(INPUT_SELECTOR));
        }

        function markInput(element) {
            if (!element) {
                return null;
            }
            if (element.hasAttribute && element.hasAttribute('data-mark-input')) {
                return element;
            }
            return element.closest ? element.closest(INPUT_SELECTOR) : null;
        }

        function cellIndex(input) {
            var cell = input && input.closest ? input.closest('td, th') : null;
            if (cell && typeof cell.cellIndex === 'number' && cell.cellIndex >= 0) {
                return cell.cellIndex;
            }
            return 0;
        }

        /* Column-major view of the grid: [[row0col0, row1col0, ...], ...]. */
        function columns() {
            var list = inputs();
            var byCell = {};
            var keys = [];
            for (var i = 0; i < list.length; i++) {
                var key = cellIndex(list[i]);
                if (!byCell[key]) {
                    byCell[key] = [];
                    keys.push(key);
                }
                byCell[key].push(list[i]);
            }
            keys.sort(function (a, b) { return a - b; });
            var result = [];
            for (var k = 0; k < keys.length; k++) {
                result.push(byCell[keys[k]]);
            }
            return result;
        }

        /*
         * The box `step` rows away in the same column. With `wrap`, running off
         * the end jumps to the neighbouring column, the way Enter behaves in a
         * spreadsheet; without it (arrow keys) the edge is a dead end.
         */
        function destination(input, step, wrap) {
            var cols = columns();
            var colIndex = -1;
            var rowIndex = -1;
            for (var c = 0; c < cols.length; c++) {
                var row = cols[c].indexOf(input);
                if (row !== -1) {
                    colIndex = c;
                    rowIndex = row;
                    break;
                }
            }
            if (colIndex === -1) {
                return null;
            }
            var nextRow = rowIndex + step;
            if (nextRow >= 0 && nextRow < cols[colIndex].length) {
                return cols[colIndex][nextRow];
            }
            if (!wrap) {
                return null;
            }
            var nextCol = cols[colIndex + (step > 0 ? 1 : -1)];
            if (!nextCol || !nextCol.length) {
                return null;
            }
            return step > 0 ? nextCol[0] : nextCol[nextCol.length - 1];
        }

        function focusInput(input) {
            if (!input) {
                return false;
            }
            if (typeof input.focus === 'function') {
                input.focus();
            }
            if (typeof input.select === 'function') {
                input.select();
            }
            return true;
        }

        function setInvalid(input, invalid) {
            if (input && input.classList) {
                input.classList.toggle(INVALID_CLASS, Boolean(invalid));
            }
        }

        function validateInput(input) {
            return validateMarkText(
                input && 'value' in input ? input.value : '',
                input && input.getAttribute ? input.getAttribute('data-mark-max') : ''
            );
        }

        function labelFor(input) {
            var label = input && input.getAttribute ? input.getAttribute('data-mark-label') : '';
            if (label) {
                return label;
            }
            var name = input && input.getAttribute ? input.getAttribute('name') : '';
            return name || 'Mark';
        }

        function showErrors(messages) {
            var box = errorBox();
            if (!box) {
                return;
            }
            if (!messages || !messages.length) {
                box.textContent = '';
                if (box.classList) {
                    box.classList.remove(ERRORS_VISIBLE_CLASS);
                }
                return;
            }
            var shown = messages.slice(0, MAX_REPORTED_ERRORS);
            if (messages.length > MAX_REPORTED_ERRORS) {
                shown.push((messages.length - MAX_REPORTED_ERRORS) + ' further mark(s) need fixing.');
            }
            var text = 'Marks not saved yet: ' + shown.join(' ');
            box.textContent = text;
            if (box.classList) {
                box.classList.add(ERRORS_VISIBLE_CLASS);
            }
        }

        function handleKeydown(event) {
            if (!event || !event.target) {
                return false;
            }
            var input = markInput(event.target);
            if (!input) {
                return false;
            }
            var key = event.key;
            var hasModifier = event.ctrlKey || event.metaKey || event.altKey;

            if (key === 'Enter') {
                // Never let Enter submit: a half-typed sheet must be saved
                // deliberately with the Save Marks button.
                if (event.preventDefault) {
                    event.preventDefault();
                }
                if (hasModifier) {
                    return false;
                }
                focusInput(destination(input, event.shiftKey ? -1 : 1, true));
                return true;
            }
            if (key === 'ArrowDown' || key === 'ArrowUp') {
                if (hasModifier) {
                    return false;
                }
                var target = destination(input, key === 'ArrowDown' ? 1 : -1, false);
                if (!target) {
                    return false;
                }
                if (event.preventDefault) {
                    event.preventDefault();
                }
                focusInput(target);
                return true;
            }
            return false;
        }

        function handleSubmit(event) {
            var list = inputs();
            var messages = [];
            var firstInvalid = null;
            for (var i = 0; i < list.length; i++) {
                var input = list[i];
                var result = validateInput(input);
                if (result.empty) {
                    setInvalid(input, false);
                    continue;
                }
                if (!result.ok) {
                    setInvalid(input, true);
                    if (!firstInvalid) {
                        firstInvalid = input;
                    }
                    messages.push(labelFor(input) + ' "' + result.value + '" ' + result.error + '.');
                    continue;
                }
                setInvalid(input, false);
                // Save the ASCII form the server understands, not ৭৫,৫.
                if (input.value !== result.value) {
                    input.value = result.value;
                }
            }
            showErrors(messages);
            if (messages.length) {
                if (event && event.preventDefault) {
                    event.preventDefault();
                }
                focusInput(firstInvalid);
                return false;
            }
            return true;
        }

        function handleFocusOut(event) {
            var input = markInput(event && event.target);
            if (!input) {
                return;
            }
            var result = validateInput(input);
            setInvalid(input, !result.empty && !result.ok);
            if (result.ok && !result.empty && input.value !== result.value) {
                input.value = result.value;
            }
        }

        function handleInput(event) {
            var input = markInput(event && event.target);
            if (!input) {
                return;
            }
            var result = validateInput(input);
            if (result.ok) {
                setInvalid(input, false);
            }
        }

        function attach() {
            var grid = gridElement();
            var form = grid && grid.closest ? grid.closest('form') : null;
            if (!form && document && typeof document.querySelector === 'function') {
                form = document.querySelector('form');
            }
            if (grid && typeof grid.addEventListener === 'function') {
                grid.addEventListener('keydown', handleKeydown);
                grid.addEventListener('focusout', handleFocusOut);
                grid.addEventListener('input', handleInput);
            }
            if (form && typeof form.addEventListener === 'function') {
                form.addEventListener('submit', handleSubmit);
            }
            return controller;
        }

        var controller = {
            attach: attach,
            handleKeydown: handleKeydown,
            handleSubmit: handleSubmit,
            handleFocusOut: handleFocusOut,
            handleInput: handleInput,
            inputs: inputs,
            columns: columns,
            destination: destination,
        };
        return controller;
    }

    var api = {
        normalizeMarkText: normalizeMarkText,
        validateMarkText: validateMarkText,
        createController: createController,
    };

    globalScope.MarksGrid = api;

    if (typeof document !== 'undefined' && document && typeof document.addEventListener === 'function') {
        document.addEventListener('DOMContentLoaded', function () {
            createController(document).attach();
        });
    }
})(typeof window !== 'undefined' ? window : globalThis);
