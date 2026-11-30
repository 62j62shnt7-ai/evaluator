'use strict';

const codePicker = document.querySelector('.sample-picker');
if (codePicker) {
    codePicker.querySelectorAll('select').forEach(select => {
        select.addEventListener('change', () => codePicker.requestSubmit());
    });
    document.getElementById('apply-calculation-code').hidden = true;
}

const referenceElement = document.getElementById('sample-reference-data');
if (referenceElement) bindReferences(JSON.parse(referenceElement.textContent));

const calculator = document.getElementById('sample-inputs');
function showWhen(form, targetName, sourceName, relevant) {
    if (!form) return;
    const target = form.elements.namedItem(targetName);
    const source = form.elements.namedItem(sourceName);
    if (!target || !source) return;
    const label = target.closest('label');
    const update = () => {
        const visible = relevant(source.value);
        label.hidden = !visible;
        target.disabled = !visible;
    };
    source.addEventListener('input', update);
    source.addEventListener('change', update);
    update();
}
showWhen(calculator, 'reviewed_rate', 'rate_basis', value => value === 'reviewed');
showWhen(calculator, 'course_position', 'D_m', value => Number(value) > 3.2 && Number(value) < 15);
for (const tankForm of document.querySelectorAll('.tank-form')) {
    showWhen(tankForm, 't2_mm', 'scope', value => value === 'local');
    showWhen(tankForm, 'ut_secondary', 'scope', value => value === 'local');
    showWhen(tankForm, 'ut_profile_reviewed', 'scope', value => value === 'local');
    showWhen(tankForm, 'course_position', 'D_m', value => Number(value) > 3.2 && Number(value) < 15);
}


function bindReferences(referenceData) {
    const sampleForm = document.getElementById('sample-inputs');
    const control = name => sampleForm.elements.namedItem(name);
    const sources = sampleForm.querySelector('.sample-sources');
    const groups = [];

    function setOptions(name, options, selected = '') {
        const select = control(name);
        select.replaceChildren(new Option('Manual entry', ''));
        for (const [value, label] of options) select.add(new Option(label, value));
        select.value = options.some(([value]) => value === selected) ? selected : '';
    }

    const choices = values => [...new Set(values)].map(value => [value, value]);

    function showSources() {
        sources.textContent = groups.flatMap(group => {
            const match = group();
            if (!match) return [];
            const edited = Object.entries(match.fields).some(([name, value]) =>
                control(name).value === '' || Number(control(name).value) !== Number(value));
            return [edited ? 'Manual value differs from ' + match.reference : match.reference];
        }).join(' · ');
    }

    function populateGroup(match, targets) {
        for (const name of targets) {
            control(name).value = match?.fields[name] ?? referenceData.factorDefaults?.[name] ?? '';
        }
        showSources();
    }

    if (referenceData.dimensions) {
        const rows = referenceData.dimensions;
        const familyRows = () => rows.filter(row => row.family === control('pipe_family').value);
        const sizeRows = () => familyRows().filter(row => row.nps === control('nps').value);
        const setSizes = selected => setOptions('nps', choices(familyRows().map(row => row.nps)), selected);
        const schedule = control('schedule');
        const setSchedules = selected => {
            if (schedule) setOptions('schedule', choices(sizeRows().map(row => row.schedule)), selected);
        };
        const hasNominal = Boolean(control('nominal_mm'));
        const lookup = () => {
            const candidates = sizeRows();
            const row = schedule ? candidates.find(item => item.schedule === schedule.value)
                : new Set(candidates.map(item => Number(item.od))).size === 1 ? candidates[0] : null;
            return row && {fields: hasNominal ? {D_outside_in: row.od, nominal_mm: row.wall}
                                            : {D_outside_in: row.od}, reference: row.reference};
        };
        const apply = () => populateGroup(lookup(), hasNominal ? ['D_outside_in', 'nominal_mm'] : ['D_outside_in']);
        setOptions('pipe_family', [['ferritic', 'Ferritic / carbon steel'], ['stainless', 'Stainless steel']],
                   referenceData.selection.pipe_family);
        setSizes(referenceData.selection.nps);
        setSchedules(referenceData.selection.schedule);
        control('pipe_family').addEventListener('change', () => { setSizes(); setSchedules(); apply(); });
        control('nps').addEventListener('change', () => { setSchedules(); apply(); });
        schedule?.addEventListener('change', apply);
        groups.push(lookup);
    }

    if (referenceData.stressLookup) {
        const {basis, target, ambient, materials} = referenceData.stressLookup;
        const stress = control(target);
        const temperature = control('design_temperature_F');
        const thickness = control('material_thickness_mm');
        let generation = 0;
        let manual = stress.value !== '';
        let citation = '';
        groups.push(() => citation ? {fields: {}, reference: citation} : null);
        setOptions('material', choices(materials), referenceData.selection.material);

        async function updateStress() {
            const request = ++generation;
            const material = control('material').value;
            const design = temperature.value || ambient;
            citation = '';
            if (!manual) stress.value = '';
            if (!material) {
                showSources();
                return;
            }
            try {
                const response = await fetch('/api/workspace/reference_preview', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({values: {...basis, material, temperature_F: design,
                        material_thickness_mm: thickness?.value}}),
                });
                if (!response.ok) throw new Error('Reference lookup failed');
                const result = await response.json();
                if (request !== generation) return;
                const entry = result.entries.find(item => item.key === 'S_allow_psi');
                if (entry && !manual) stress.value = entry.amount;
                if (entry) {
                    const designLabel = temperature.value ? `Design temperature ${design} °F` : 'Ambient design temperature 25 °C / 77 °F';
                    const provenance = manual && Number(stress.value) !== Number(entry.amount)
                        ? 'Manual S retained. Library basis: ' : '';
                    citation = [designLabel, provenance + entry.reference, ...(entry.notes || [])].join(' · ');
                    manual = manual && Number(stress.value) !== Number(entry.amount);
                } else {
                    citation = result.missing.join(' ');
                }
            } catch {
                if (request !== generation) return;
                citation = 'Reference lookup unavailable. Enter a reviewed allowable stress.';
            }
            showSources();
        }

        for (const input of [control('material'), temperature, thickness]) {
            input?.addEventListener('change', updateStress);
        }
        stress.addEventListener('input', () => { manual = stress.value !== ''; });
        stress.addEventListener('change', updateStress);
        if (control('material').value) updateStress();
    }

    if (referenceData.liquidStrength) {
        const grades = referenceData.liquidStrength;
        const lookup = () => {
            const row = grades[control('material').value];
            return row && {fields: {SMYS_psi: row.value}, reference: row.reference};
        };
        setOptions('material', choices(Object.keys(grades)), referenceData.selection.material);
        control('material').addEventListener('change', () => populateGroup(lookup(), ['SMYS_psi']));
        groups.push(lookup);
    }

    if (referenceData.liquidWeld) {
        const weld = referenceData.liquidWeld;
        const lookup = () => {
            const value = weld.values[control('liquid_weld').value];
            return value && {fields: {E_weld: value}, reference: weld.reference};
        };
        setOptions('liquid_weld', choices(Object.keys(weld.values)), referenceData.selection.liquid_weld);
        control('liquid_weld').addEventListener('change', () => populateGroup(lookup(), ['E_weld']));
        groups.push(lookup);
    }

    if (referenceData.gas) {
        const gas = referenceData.gas;
        const bind = (name, options, lookup, target) => {
            setOptions(name, options, referenceData.selection[name]);
            const apply = () => populateGroup(lookup(), [target]);
            control(name).addEventListener('change', apply);
            groups.push(lookup);
            return apply;
        };
        const match = (target, value, reference) => value && {fields: {[target]: value}, reference};
        setOptions('product_form', choices(gas.forms), referenceData.selection.product_form);
        const updateGrade = bind('material', choices(Object.keys(gas.grades)), () =>
            match('SMYS_psi', gas.gradeForms[control('material').value]?.includes(control('product_form').value) && gas.grades[control('material').value],
                  gas.smys_reference), 'SMYS_psi');
        control('product_form').addEventListener('change', updateGrade);
        bind('temperature', Object.keys(gas.temperatures).map(value => [value, value === gas.ambient ? 'Ambient 25 °C / 77 °F' : value + ' °F']), () =>
            match('T_temp', gas.temperatures[control('temperature').value], gas.temperature_reference), 'T_temp');
        bind('basic_class', Object.keys(gas.classes).map(value => [value, 'Class ' + value]), () =>
            match('F_class', gas.classes[control('basic_class').value], gas.class_reference), 'F_class');
    }

    if (referenceData.structural) {
        const {tables, sizes, classes} = referenceData.structural;
        const selection = referenceData.selection;
        const material = 'structural_material';
        const temperature = 'structural_temperature';
        const size = 'structural_nps';
        const pressureClass = 'structural_class';
        const thickness = control('structural_mm');
        const source = sampleForm.querySelector('.structural-source');
        const table = () => tables.find(row => row.material === control(material).value &&
                                              row.temperature === control(temperature).value);
        const cell = () => table()?.cells[control(size).value]?.[control(pressureClass).value];
        const temperatures = {
            '400': '400 °F (205 °C)', '750': '750 °F (400 °C)',
            '1000': '1000 °F (540 °C)', '1100': '1100 °F (595 °C)'
        };
        const setTemperatures = selected => setOptions(temperature, tables
            .filter(row => row.material === control(material).value)
            .map(row => [row.temperature, temperatures[row.temperature]]), selected);
        const normalizedSize = nps => ({'1/2': '0.5', '3/4': '0.75', '1 1/2': '1.5'})[nps] ?? nps;

        setOptions(material, choices(tables.map(row => row.material)), selection[material]);
        setTemperatures(selection[temperature]);
        setOptions(size, choices(sizes), selection[size]);
        setOptions(pressureClass, classes.map(value => [value, 'Class ' + value]), selection[pressureClass]);

        let autoValue = cell();
        const showStructuralSource = () => {
            const value = cell();
            if (value && Number(thickness.value) === Number(value)) {
                source.textContent = table().reference + ' · ' + value + ' mm';
            } else if (thickness.value) {
                source.textContent = 'Manual structural minimum';
            } else if ([material, temperature, size, pressureClass].every(name => control(name).value)) {
                source.textContent = 'No Annex D value for this combination. Enter a reviewed structural minimum.';
            } else {
                source.textContent = 'Select all four lookup inputs or enter a reviewed structural minimum.';
            }
        };

        const apply = () => {
            const value = cell();
            if (value) {
                thickness.value = value;
            } else if (autoValue && Number(thickness.value) === Number(autoValue)) {
                thickness.value = '';
            }
            autoValue = value;
            showStructuralSource();
        };
        control(material).addEventListener('change', () => { setTemperatures(); apply(); });
        for (const name of [temperature, size, pressureClass]) control(name).addEventListener('change', apply);
        for (const name of ['pipe_family', 'nps']) {
            control(name).addEventListener('change', () => {
                control(size).value = normalizedSize(control('nps').value);
                apply();
            });
        }
        thickness.addEventListener('input', showStructuralSource);
        showStructuralSource();
    }

    sampleForm.addEventListener('input', showSources);
    showSources();
}

const libraryFilters = document.querySelector('.dimension-filters');
if (libraryFilters) {
    const family = document.getElementById('library-family');
    const nps = document.getElementById('library-nps');
    const schedule = document.getElementById('library-schedule');
    const rows = [...document.querySelectorAll('#pipe-dimensions tbody tr')];

    function resetOptions(select, values, label) {
        const current = select.value;
        const unique = [...new Set(values)];
        select.replaceChildren(new Option(label, ''), ...unique.map(value => new Option(value, value)));
        select.value = unique.includes(current) ? current : '';
    }

    function filterLibrary() {
        const byFamily = rows.filter(row => !family.value || row.dataset.family === family.value);
        resetOptions(nps, byFamily.map(row => row.dataset.nps), 'All sizes');
        const bySize = byFamily.filter(row => !nps.value || row.dataset.nps === nps.value);
        resetOptions(schedule, bySize.map(row => row.dataset.schedule), 'All schedules');
        const visible = new Set(bySize.filter(row => !schedule.value || row.dataset.schedule === schedule.value));
        for (const row of rows) row.hidden = !visible.has(row);
        document.getElementById('dimension-count').textContent = visible.size + ' of ' + rows.length + ' entries';
    }

    libraryFilters.addEventListener('change', filterLibrary);
    libraryFilters.hidden = false;
    filterLibrary();
}


for (const filters of document.querySelectorAll('.reference-filters[data-table]')) {
    const table = document.getElementById(filters.dataset.table);
    const rows = [...table.tBodies[0].rows];
    const selects = [...filters.querySelectorAll('select')];
    const query = filters.querySelector('input');
    const count = filters.querySelector('[role="status"]');

    function narrowOptions(candidates, select) {
        const selected = select.value;
        const entries = [...new Set(candidates.map(row => row.dataset[select.name]))]
            .filter(Boolean).sort((a, b) => a.localeCompare(b, undefined, {numeric: true}));
        select.replaceChildren(new Option('All', ''),
            ...entries.map(entry => new Option(entry, entry)));
        select.value = entries.includes(selected) ? selected : '';
        select.disabled = entries.length === 0;
        return select.value ? candidates.filter(row => row.dataset[select.name] === select.value) : candidates;
    }

    const filter = () => {
        const candidates = selects.reduce(narrowOptions, rows);
        const terms = query.value.trim().toLowerCase().split(/\s+/);
        const visible = new Set(candidates.filter(row => {
            const text = row.textContent.toLowerCase();
            return terms.every(term => text.includes(term));
        }));
        for (const row of rows) row.hidden = !visible.has(row);
        count.textContent = visible.size + ' of ' + rows.length + ' entries';
    };
    filters.addEventListener('input', filter);
    filters.addEventListener('change', filter);
    filters.hidden = false;
    filter();
}

const sourceFilters = document.getElementById('asme-source-filters');
if (sourceFilters) {
    const edition = sourceFilters.elements.code;
    const table = sourceFilters.elements.table;
    const available = [...document.querySelector('#asme-table-options').content.querySelectorAll('option')];

    function updateTables() {
        const previous = table.value;
        const choices = available.filter(option => option.dataset.edition === edition.value);
        table.replaceChildren(new Option('All tables', ''), ...choices.map(option => option.cloneNode(true)));
        table.value = choices.some(option => option.value === previous) ? previous : '';
        table.disabled = choices.length === 0;
    }

    edition.addEventListener('change', updateTables);
    updateTables();
}
