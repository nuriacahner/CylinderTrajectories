"""CylinderTrajectories - Fusion 360 add-in. THIS FILE IS THE SHELL, NOT THE WORK.

Lifecycle, the toolbar button (PSI > Implant, falling back to Solid > Create) and event
wiring. All the real code lives in ct_core.py and is RE-IMPORTED FRESH on every command,
so editing it takes effect on the next click. Only changes to this file need the add-in
stopped and run again.
"""

import adsk.core
import adsk.fusion

import importlib
import os
import sys
import time
import traceback

CMD_ID = 'CylinderTrajectories_Make'
CMD_NAME = 'Trajectories From Cylinders'
CMD_TOOLTIP = (
    'Turn the screw and k-wire cylinders into a tagged trajectory sketch.\n\n'
    'One line per cylinder, from the centre of one base to the other (the bases are '
    'included, then deleted), drawn head -> tip and tagged with ID, role and fragment, '
    'ready for the Osteotomy Planner\'s Sync.'
)

ADDIN_DIR = os.path.dirname(os.path.realpath(__file__))
RES_DIR = os.path.join(ADDIN_DIR, 'resources', 'CylinderTrajectories')
LOG_PATH = os.path.join(ADDIN_DIR, 'CylinderTrajectories.log')
OWN_MODULES = ('ct_core', 'ct_geom')
FALLBACK_PANEL = 'SolidCreatePanel'

_app = None
_ui = None
_handlers = []
_controls = []


def _log(msg):
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as fh:
            fh.write('%s  %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
    except Exception:
        pass


def _core():
    """Fresh import of the worker module (hot reload). Fusion runs every add-in in ONE
    Python: drop same-named modules loaded from elsewhere, keep this folder first."""
    while ADDIN_DIR in sys.path:
        sys.path.remove(ADDIN_DIR)
    sys.path.insert(0, ADDIN_DIR)
    here = os.path.normcase(ADDIN_DIR)
    for name in OWN_MODULES:
        mod = sys.modules.get(name)
        if mod and os.path.normcase(os.path.dirname(os.path.realpath(mod.__file__))) != here:
            del sys.modules[name]
    if 'ct_core' in sys.modules:
        return importlib.reload(sys.modules['ct_core'])
    return importlib.import_module('ct_core')


def _fail(where):
    tb = traceback.format_exc()
    _log('%s\n%s' % (where, tb))
    if _ui:
        _ui.messageBox('%s\n\n%s\n\nFull traceback in\n%s'
                       % (where, tb.strip().splitlines()[-1], LOG_PATH), CMD_NAME)


class _Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = args.command
            _core().on_created(_app, cmd)
            for h, ev in ((_Execute(), cmd.execute),
                          (_Changed(), cmd.inputChanged),
                          (_Validate(), cmd.validateInputs)):
                ev.add(h)
                _handlers.append(h)
        except Exception:
            _fail('Trajectories From Cylinders could not open its dialog.')


class _Execute(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            sys.modules['ct_core'].on_execute(_app, args.command)
        except Exception:
            _fail('Trajectories From Cylinders failed.')


class _Changed(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            sys.modules['ct_core'].on_input_changed(
                _app, args.input.parentCommand.commandInputs, args.input.id)
        except Exception:
            _log(traceback.format_exc())


class _Validate(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            args.areInputsValid = sys.modules['ct_core'].on_validate(args.inputs)
        except Exception:
            args.areInputsValid = False


def _place(cmd_def):
    ctrls = []
    try:
        if ADDIN_DIR not in sys.path:
            sys.path.insert(0, ADDIN_DIR)
        import psi_tab
        c = psi_tab.place(_ui, cmd_def, 'implant')
        if c:
            ctrls.append(('psi', c))
    except Exception:
        _log('PSI tab not available\n' + traceback.format_exc())
    if not ctrls:
        panel = _ui.allToolbarPanels.itemById(FALLBACK_PANEL)
        if panel:
            old = panel.controls.itemById(CMD_ID)
            if old:
                old.deleteMe()
            ctrls.append(('panel', panel.controls.addCommand(cmd_def)))
    return ctrls


def run(context):
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface
        old = _ui.commandDefinitions.itemById(CMD_ID)
        if old:
            old.deleteMe()
        cmd_def = _ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_TOOLTIP, RES_DIR)
        h = _Created()
        cmd_def.commandCreated.add(h)
        _handlers.append(h)
        _controls[:] = _place(cmd_def)
        _log('started (%s)' % ', '.join(k for k, _c in _controls))
    except Exception:
        _fail('CylinderTrajectories failed to start.')


def stop(context):
    try:
        for kind, ctrl in _controls:
            try:
                if kind == 'psi':
                    import psi_tab
                    psi_tab.unplace(_ui, CMD_ID)
                else:
                    ctrl.deleteMe()
            except Exception:
                pass
        _controls[:] = []
        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()
        _handlers[:] = []
        _log('stopped')
    except Exception:
        _fail('CylinderTrajectories failed to stop.')
