'use strict';
const sections = [
  ['Overview', 'index.html', 'Tool motor, current monitoring, local shutdown and bench results'],
  ['Block diagram', 'block-diagram.html', 'Signal paths, shunt, comparator, latch, J3 fault output and J4 UART'],
  ['Component selection', 'components.html', 'DRV8871, PIC18F57Q43, MCP6002, LM393 and arm latch'],
  ['Bill of materials', 'bom.html', 'Component prices, DigiKey costs, KiCad BOM, R7, D6 and branch fuses'],
  ['Schematic', 'schematic.html', 'Circuit, pin map, test points and schematic PDF'],
  ['Power budget', 'power-budget.html', 'Motor supply, logic supply, current sense gain and trip threshold'],
  ['Bench review', 'review.html', 'Motor test, LEDs, jumper settings, source code and HEX'],
  ['Microcontroller Code', 'microcontroller-code.html', 'SOLO100, J4 UART, PITCH reply, buttons, LEDs, motor demonstration and PIC firmware ZIP'],
  ['PCB design', 'pcb.html', 'Board photographs, layout, layers, DRC, KiCad and fabrication files'],
  ['Hardware V2.0', 'hardware-v2.html', 'Next revision, current trip, measurement and shared stop'],
  ['Resources', 'resources.html', 'MPLAB X project, SOLO100, robotic arm code, Python, 3D-printed enclosure, CAD, STEP, STL, Gerbers and BOM']
];
const dialog = document.querySelector('#search-dialog');
const query = document.querySelector('#query');
const matches = document.querySelector('#matches');
function search() {
  const term = query.value.toLowerCase().trim();
  matches.replaceChildren();
  for (const [name, url, desc] of sections) {
    if (!(name + ' ' + desc).toLowerCase().includes(term)) continue;
    const item = document.createElement('li');
    const link = document.createElement('a');
    link.href = url;
    link.textContent = name;
    item.append(link, document.createTextNode(' — ' + desc));
    matches.append(item);
  }
  if (!matches.children.length) {
    const item = document.createElement('li');
    item.textContent = 'No matching pages.';
    matches.append(item);
  }
}
function openSearch() {
  dialog.showModal();
  query.value = '';
  search();
  query.focus();
}
document.querySelector('#search-open').addEventListener('click', openSearch);
document.querySelector('#search-close').addEventListener('click', () => dialog.close());
query.addEventListener('input', search);
document.addEventListener('keydown', event => {
  if (event.key === '/' && !dialog.open && !event.target.closest('input, textarea, select')) {
    event.preventDefault();
    openSearch();
  }
});
const resistor = document.querySelector('#r7');
if (resistor) {
  resistor.addEventListener('change', () => {
    const reference = 5 * 10 / (Number(resistor.value) + 10);
    document.querySelector('#trip-estimate').textContent =
      reference.toFixed(3) + ' V reference · ' + (reference / 2.1).toFixed(3) + ' A calculated trip';
  });
}
const slider = document.querySelector('#model-current');
if (slider) {
  let tripped = false;
  const reset = document.querySelector('#model-rearm');
  const reference = 5 * 10 / 53;
  function render() {
    const amperes = Number(slider.value);
    const over = amperes * 2.1 > reference;
    if (over) tripped = true;
    document.querySelector('#model-reading').textContent = amperes.toFixed(2) + ' A';
    document.querySelector('#model-state').textContent = tripped ? 'Tripped · drive disabled' : 'Armed · drive permitted';
    reset.disabled = over || !tripped;
  }
  reset.addEventListener('click', () => { tripped = false; render(); });
  slider.addEventListener('input', render);
  render();
}
