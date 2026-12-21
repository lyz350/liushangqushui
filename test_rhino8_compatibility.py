"""Host-independent regressions for Rhino's IronPython 2.7 entry script.

The test runner is Python 3; the production script must remain Python 2.7.
No Rhino document, image, or reference asset is written by these tests.
"""

import ast
import copy
import hashlib
import json
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tokenize
from types import ModuleType, SimpleNamespace
from uuid import UUID, uuid4

import pytest


SCRIPT = Path(__file__).with_name("rhino8_import_align_and_capture.py")

# Python 2.7 language grammar (CPython's Grammar/Grammar), excluding interactive
# entry points. Keep this independent of the host's Python 3 AST grammar.
PY27_GRAMMAR = r"""
file_input: (NEWLINE | stmt)* ENDMARKER
decorator: '@' dotted_name [ '(' [arglist] ')' ] NEWLINE
decorators: decorator+
decorated: decorators (classdef | funcdef)
funcdef: 'def' NAME parameters ':' suite
parameters: '(' [varargslist] ')'
varargslist: ((fpdef ['=' test] ',')* ('*' NAME [',' '**' NAME] | '**' NAME) | fpdef ['=' test] (',' fpdef ['=' test])* [','])
fpdef: NAME | '(' fplist ')'
fplist: fpdef (',' fpdef)* [',']
stmt: simple_stmt | compound_stmt
simple_stmt: small_stmt (';' small_stmt)* [';'] NEWLINE
small_stmt: (expr_stmt | print_stmt | del_stmt | pass_stmt | flow_stmt | import_stmt | global_stmt | exec_stmt | assert_stmt)
expr_stmt: testlist (augassign (yield_expr | testlist) | ('=' (yield_expr | testlist))*)
augassign: ('+=' | '-=' | '*=' | '/=' | '%=' | '&=' | '|=' | '^=' | '<<=' | '>>=' | '**=' | '//=')
print_stmt: 'print' ([test (',' test)* [',']] | '>>' test [(',' test)+ [',']])
del_stmt: 'del' exprlist
pass_stmt: 'pass'
flow_stmt: break_stmt | continue_stmt | return_stmt | raise_stmt | yield_stmt
break_stmt: 'break'
continue_stmt: 'continue'
return_stmt: 'return' [testlist]
yield_stmt: yield_expr
raise_stmt: 'raise' [test [',' test [',' test]]]
import_stmt: import_name | import_from
import_name: 'import' dotted_as_names
import_from: ('from' ('.'* dotted_name | '.'+) 'import' ('*' | '(' import_as_names ')' | import_as_names))
import_as_name: NAME ['as' NAME]
dotted_as_name: dotted_name ['as' NAME]
import_as_names: import_as_name (',' import_as_name)* [',']
dotted_as_names: dotted_as_name (',' dotted_as_name)*
dotted_name: NAME ('.' NAME)*
global_stmt: 'global' NAME (',' NAME)*
exec_stmt: 'exec' expr ['in' test [',' test]]
assert_stmt: 'assert' test [',' test]
compound_stmt: if_stmt | while_stmt | for_stmt | try_stmt | with_stmt | funcdef | classdef | decorated
if_stmt: 'if' test ':' suite ('elif' test ':' suite)* ['else' ':' suite]
while_stmt: 'while' test ':' suite ['else' ':' suite]
for_stmt: 'for' exprlist 'in' testlist ':' suite ['else' ':' suite]
try_stmt: ('try' ':' suite ((except_clause ':' suite)+ ['else' ':' suite] ['finally' ':' suite] | 'finally' ':' suite))
with_stmt: 'with' with_item (',' with_item)* ':' suite
with_item: test ['as' expr]
except_clause: 'except' [test [('as' | ',') test]]
suite: simple_stmt | NEWLINE INDENT stmt+ DEDENT
testlist_safe: old_test [(',' old_test)+ [',']]
old_test: or_test | old_lambdef
old_lambdef: 'lambda' [varargslist] ':' old_test
test: or_test ['if' or_test 'else' test] | lambdef
or_test: and_test ('or' and_test)*
and_test: not_test ('and' not_test)*
not_test: 'not' not_test | comparison
comparison: expr (comp_op expr)*
comp_op: '<' | '>' | '==' | '>=' | '<=' | '<>' | '!=' | 'in' | 'not' 'in' | 'is' | 'is' 'not'
expr: xor_expr ('|' xor_expr)*
xor_expr: and_expr ('^' and_expr)*
and_expr: shift_expr ('&' shift_expr)*
shift_expr: arith_expr (('<<' | '>>') arith_expr)*
arith_expr: term (('+' | '-') term)*
term: factor (('*' | '/' | '%' | '//') factor)*
factor: ('+' | '-' | '~') factor | power
power: atom trailer* ['**' factor]
atom: ('(' [yield_expr | testlist_comp] ')' | '[' [listmaker] ']' | '{' [dictorsetmaker] '}' | '`' testlist1 '`' | NAME | NUMBER | STRING+)
listmaker: test (list_for | (',' test)* [','])
testlist_comp: test (comp_for | (',' test)* [','])
lambdef: 'lambda' [varargslist] ':' test
trailer: '(' [arglist] ')' | '[' subscriptlist ']' | '.' NAME
subscriptlist: subscript (',' subscript)* [',']
subscript: '.' '.' '.' | test | [test] ':' [test] [sliceop]
sliceop: ':' [test]
exprlist: expr (',' expr)* [',']
testlist: test (',' test)* [',']
dictorsetmaker: ( (test ':' test (comp_for | (',' test ':' test)* [','])) | (test (comp_for | (',' test)* [','])) )
classdef: 'class' NAME ['(' [testlist] ')'] ':' suite
arglist: (argument ',')* (argument [','] | '*' test (',' argument)* [',' '**' test] | '**' test)
argument: test [comp_for] | test '=' test
list_iter: list_for | list_if
list_for: 'for' exprlist 'in' testlist_safe [list_iter]
list_if: 'if' old_test [list_iter]
comp_iter: comp_for | comp_if
comp_for: 'for' exprlist 'in' or_test [comp_iter]
comp_if: 'if' old_test [comp_iter]
testlist1: test (',' test)*
yield_expr: 'yield' [testlist]
"""


@pytest.fixture(scope="module")
def py27_parser():
    try:
        from lib2to3.pgen2 import driver, pgen
    except ImportError:
        try:
            from blib2to3.pgen2 import driver, pgen
        except ImportError:
            pytest.skip("Python 2.7 grammar parser requires lib2to3 or blib2to3")
    grammar = pgen.ParserGenerator("<Python-2.7-grammar>", io.StringIO(PY27_GRAMMAR)).make_grammar()
    return driver.Driver(grammar)


def test_utf8_encoding_cookie_in_first_two_lines():
    raw = SCRIPT.read_bytes()
    header = b"\n".join(raw.splitlines()[:2])
    assert re.search(br"(?m)^[ \t\f]*#.*?coding[:=][ \t]*utf[-_]8\b", header), (
        "_RunPythonScript uses IronPython 2.7: declare UTF-8 on line 1 or 2"
    )
    assert tokenize.detect_encoding(io.BytesIO(raw).readline)[0] in ("utf-8", "utf-8-sig")
    raw.decode("utf-8-sig")


def test_source_has_no_fstrings_annotations_or_other_python3_only_ast():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8-sig"))
    forbidden = (ast.JoinedStr, ast.AnnAssign, ast.AsyncFunctionDef, ast.Await,
                 ast.NamedExpr, ast.Nonlocal, ast.YieldFrom)
    for node in ast.walk(tree):
        assert not isinstance(node, forbidden), "Python 3-only {} at line {}".format(
            type(node).__name__, getattr(node, "lineno", "?")
        )
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            assert not node.args.posonlyargs and not node.args.kwonlyargs
            assert getattr(node, "returns", None) is None
            args = node.args.args + [a for a in (node.args.vararg, node.args.kwarg) if a]
            assert all(arg.annotation is None for arg in args)


def test_source_parses_with_actual_python27_grammar(py27_parser):
    py27_parser.parse_string(SCRIPT.read_text(encoding="utf-8-sig").rstrip() + "\n")


@pytest.mark.parametrize("source", [
    "x = f'value {1}'\n", "def f(x: int):\n    pass\n",
    "def f() -> int:\n    return 1\n", "x: int = 1\n",
    "raise RuntimeError() from None\n", "async def f():\n    pass\n",
])
def test_python27_parser_rejects_known_incompatible_syntax(py27_parser, source):
    # Prevent an accidentally substituted permissive Python 3 grammar going green.
    with pytest.raises(Exception):
        py27_parser.parse_string(source)


def test_python27_parser_accepts_legacy_print_unicode_and_comprehensions(py27_parser):
    py27_parser.parse_string("print u'Rhino'\nids = {obj.Id for obj in objects}\n")


class Point:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.X, self.Y, self.Z = x, y, z

    def Transform(self, transform):
        result = transform.apply(self)
        self.X, self.Y, self.Z = result.X, result.Y, result.Z

    def __mul__(self, scale):
        return Point(self.X * scale, self.Y * scale, self.Z * scale)


Point.Origin = Point()


class Affine:
    """Uniform scale/translation with Rhino's right-to-left multiplication."""

    def __init__(self, scale=1.0, translation=(0.0, 0.0, 0.0)):
        self.scale, self.translation = scale, translation

    @staticmethod
    def Translation(*args):
        if len(args) == 1:
            args = (args[0].X, args[0].Y, args[0].Z)
        return Affine(translation=args)

    @staticmethod
    def Scale(origin, scale):
        assert (origin.X, origin.Y, origin.Z) == (0, 0, 0)
        return Affine(scale)

    def __mul__(self, other):
        return Affine(self.scale * other.scale, tuple(
            self.scale * b + a for a, b in zip(self.translation, other.translation)
        ))

    def apply(self, point):
        return Point(*(self.scale * value + offset for value, offset in zip(
            (point.X, point.Y, point.Z), self.translation
        )))


class Attributes:
    def __init__(self, layer_index=0, material_index=73):
        self.LayerIndex = layer_index
        self.MaterialIndex = material_index
        self.MaterialSource = 1
        self.ColorSource = 0
        self.user_strings = {}

    def Duplicate(self):
        return copy.deepcopy(self)

    def GetUserString(self, key):
        return self.user_strings.get(key)

    def SetUserString(self, key, value):
        self.user_strings[key] = value


class SceneObject:
    def __init__(self, point, material_index=73):
        self.Id = uuid4()
        self.Attributes = Attributes(material_index=material_index)
        self.point = point
        self.Geometry = self
        self.IsDeleted = False
        self.IsHidden = False
        self.IsLocked = False
        self.IsInstanceDefinitionGeometry = False

    def GetBoundingBox(self, *args):
        return SimpleNamespace(Min=self.point, Max=self.point, Center=self.point, IsValid=True)


class ObjectEnumeratorSettings:
    def __init__(self):
        self.NormalObjects = True
        self.LockedObjects = False
        self.HiddenObjects = False
        self.IdefObjects = False
        self.DeletedObjects = False


class ObjectTable:
    def __init__(self, harness, document):
        self.harness = harness
        self.document = document
        self.enumerations = []
        self.objects = {}
        self.transforms = []
        self.attribute_edits = []

    def _filtered(self, settings):
        for obj in list(self.objects.values()):
            if obj.IsDeleted and not settings.DeletedObjects:
                continue
            if obj.IsInstanceDefinitionGeometry and not settings.IdefObjects:
                continue
            layer = self.document.Layers[obj.Attributes.LayerIndex]
            hidden = obj.IsHidden or not layer.IsVisible
            if hidden:
                if settings.HiddenObjects:
                    yield obj
            elif obj.IsLocked:
                if settings.LockedObjects:
                    yield obj
            elif settings.NormalObjects:
                yield obj

    def __iter__(self):
        # Rhino's default enumeration omits objects on hidden layers.
        return iter(self._filtered(ObjectEnumeratorSettings()))

    def GetObjectList(self, settings):
        assert isinstance(settings, ObjectEnumeratorSettings)
        self.enumerations.append(copy.deepcopy(vars(settings)))
        return list(self._filtered(settings))

    def FindId(self, object_id):
        return self.objects.get(object_id)

    Find = FindId

    def Transform(self, object_id, transform, delete_original):
        assert isinstance(object_id, UUID), "Rhino Transform overload must receive the original Guid"
        obj = self.objects[object_id]
        if self.harness.failure == "transform":
            return UUID(int=0)
        replacement = SceneObject(transform.apply(obj.point))
        replacement.Attributes = obj.Attributes.Duplicate()
        if delete_original:
            del self.objects[object_id]
        self.objects[replacement.Id] = replacement
        self.transforms.append((object_id, replacement.Id, transform))
        return replacement.Id

    def ModifyAttributes(self, object_id, attributes, quiet):
        assert object_id in self.objects, "Attributes were applied to a deleted/stale Guid"
        if self.harness.failure == "attributes":
            return False
        self.objects[object_id].Attributes = attributes.Duplicate()
        self.attribute_edits.append(object_id)
        return True


class Layer:
    def __init__(self, name=""):
        self.Name = name
        self.Index = 0
        self.RenderMaterialIndex = -1
        self.IsDeleted = False
        self.IsVisible = True
        self._table_token = None
        self._source_layer = None
        self._private_copy = False
        self._ensure_private_calls = 0

    def __setattr__(self, name, value):
        if name in ("IsVisible", "RenderMaterialIndex") and getattr(self, "_table_token", None) is not None:
            assert self._private_copy, "Call Layer.EnsurePrivateCopy before changing layer properties"
        object.__setattr__(self, name, value)

    def EnsurePrivateCopy(self):
        # Rhino mutates this wrapper in place; it does not return another Layer.
        self._private_copy = True
        self._ensure_private_calls += 1

    def CommitChanges(self):
        raise AssertionError("Use the explicitly targeted document.Layers.Modify")


class LayerTable:
    def __init__(self, document):
        self.document = document
        self.token = object()
        self.modifications = []
        self.layers = []
        self.Add(Layer("L3_Kinetic_Showcases"))

    def __iter__(self):
        return (self[index] for index in range(len(self.layers)))

    def __getitem__(self, index):
        # Document-backed handles are separate from the stored table state.
        # Detaching and editing a handle must not commit changes on its own.
        handle = copy.copy(self.layers[index])
        handle._source_layer = self.layers[index]
        handle._private_copy = False
        handle._ensure_private_calls = 0
        return handle

    def FindName(self, name):
        return next((self[index] for index, layer in enumerate(self.layers) if layer.Name == name), None)

    def Add(self, layer):
        stored = copy.copy(layer)
        stored.Index = len(self.layers)
        stored._table_token = self.token
        stored._source_layer = None
        stored._private_copy = False
        stored._ensure_private_calls = 0
        self.layers.append(stored)
        return stored.Index

    def Modify(self, layer, index, quiet):
        assert quiet is True
        assert 0 <= index < len(self.layers)
        current = self.layers[index]
        assert layer is not current, "Modify must receive the document-backed handle"
        assert layer._source_layer is current, "Handle must come from the target layer"
        assert layer._private_copy and layer._ensure_private_calls == 1
        assert layer._table_token is self.token, "Layer belongs to another document"
        assert layer.Index == index and layer.Name == current.Name
        stage = ("source_hide" if self.document.source else "destination_hide")
        if layer.Name != "L0_DWG_Aligned_ABCD":
            stage = "material_modify"
        success = self.document.harness.failure != stage
        self.modifications.append({
            "stage": stage, "index": index, "quiet": quiet, "success": success,
            "ensure_private_calls": layer._ensure_private_calls,
            "before": (current.IsVisible, current.RenderMaterialIndex),
            "requested": (layer.IsVisible, layer.RenderMaterialIndex),
        })
        if not success:
            return False
        stored = copy.copy(layer)
        stored._source_layer = None
        stored._private_copy = False
        stored._ensure_private_calls = 0
        self.layers[index] = stored
        return True


class Document:
    """Separate object/layer tables, as required by RhinoDoc.CreateHeadless."""

    def __init__(self, harness, source=False):
        self.harness, self.source = harness, source
        self.Objects = ObjectTable(harness, self)
        self.Layers = LayerTable(self)
        self.ModelUnitSystem = "meters"
        self.ModelAbsoluteTolerance = 0.01
        self.adjustments = []
        self.disposed = False
        self.dispose_count = 0

    def AdjustModelUnitSystem(self, units, scale):
        self.adjustments.append((units, scale))
        # Model Rhino's scaling semantics so a mistaken True cannot go unnoticed.
        if scale and units != self.ModelUnitSystem:
            factor = 0.001 if units == "meters" else 1000.0
            for obj in self.Objects.objects.values():
                obj.point = obj.point * factor
        self.ModelUnitSystem = units

    def SaveAs(self, path):
        assert self.source, "Only the independent DWG document may be saved"
        self.harness.save_attempts.append(str(path))
        if self.harness.failure == "save":
            return False
        snapshot = (self.ModelUnitSystem, copy.deepcopy(self.Layers.layers),
                    copy.deepcopy(list(self.Objects.objects.values())), self.ModelAbsoluteTolerance)
        self.harness.cache_snapshots[str(path)] = snapshot
        Path(path).write_bytes(b"mock 3dm; geometry snapshot held in harness")
        return True

    def Import(self, path):
        assert not self.source, "Destination Import must not be used for raw DWG"
        path = str(path)
        assert path.endswith(".3dm"), "Raw DWG must go through FileDwg.Read"
        self.harness.import_attempts.append(path)
        if path == str(self.harness.model_path):
            if self.harness.failure == "import":
                return False
            obj = SceneObject(Point(1, 2, 3))
            self.Objects.objects[obj.Id] = obj
            return True
        assert path in self.harness.cache_snapshots, "Import requires a saved cache"
        if self.harness.failure == "cacheimport":
            return False
        if self.harness.failure == "empty_cacheimport":
            return True
        units, layers, objects, tolerance = self.harness.cache_snapshots[path]
        assert units == self.ModelUnitSystem == "meters"
        layer_indices = {}
        for old_layer in layers:
            layer = self.Layers.FindName(old_layer.Name)
            if layer is None:
                layer = copy.deepcopy(old_layer)
                self.Layers.Add(layer)
            layer_indices[old_layer.Index] = layer.Index
        for old in objects:
            obj = SceneObject(copy.deepcopy(old.point))
            obj.Attributes = old.Attributes.Duplicate()
            obj.Attributes.LayerIndex = layer_indices[old.Attributes.LayerIndex]
            self.Objects.objects[obj.Id] = obj
        return True

    def Dispose(self):
        self.dispose_count += 1
        self.disposed = True


class RhinoHarness:
    """Only FileDwg.Read(source, millimetre options) can load the fake DWG."""

    def __init__(self, tmp_path, failure=None):
        self.root, self.failure = tmp_path, failure
        self.saved, self.messages = [], []
        self.dwg_reads, self.sources, self.import_attempts = [], [], []
        self.save_attempts, self.static_reads = [], []
        self.cache_snapshots = {}
        self.dwg_path = tmp_path / "source.dwg"
        self.model_path = tmp_path / "scene.3dm"
        self.dwg_path.write_bytes(b"test DWG placeholder")
        self.model_path.write_bytes(b"test model placeholder")
        self.doc = Document(self)
        self.objects = self.doc.Objects
        self.original = SceneObject(Point(10, 5, -1), material_index=73)
        self.objects.objects[self.original.Id] = self.original
        self.original_attributes = copy.deepcopy(vars(self.original.Attributes))
        self.materials = [SimpleNamespace(Name="Detailed glass", Transparency=0.65)]
        self.original_material = copy.deepcopy(vars(self.materials[0]))
        self.doc.Materials = self
        self.capture_count = 0
        if failure == "import":
            self.doc.Layers.layers[0].Name = "Default"
        vp = SimpleNamespace(
            ChangeToPerspectiveProjection=lambda *a: True,
            SetCameraLocations=lambda *a: True,
        )
        self.view = SimpleNamespace(ActiveViewport=vp, Redraw=lambda: None,
                                    CaptureToBitmap=self.capture)
        self.doc.Views = SimpleNamespace(ActiveView=self.view, Redraw=lambda: None)

    @property
    def Count(self):
        return len(self.materials)

    def __getitem__(self, index):
        return self.materials[index]

    def Add(self, material):
        self.materials.append(material)
        return len(self.materials) - 1

    def capture(self, *args):
        self.capture_count += 1
        if self.failure == "capture" or (self.failure == "second_capture" and self.capture_count == 2):
            return None
        return SimpleNamespace(Save=self.save_bitmap, Dispose=lambda: None)

    def save_bitmap(self, path, *args):
        if self.failure == "bitmap_save":
            raise IOError("mock bitmap write failed")
        self.saved.append(str(path))

    def create_headless(self, template):
        assert template is None
        source = Document(self, source=True)
        assert source is not self.doc and source.Objects is not self.doc.Objects
        self.sources.append(source)
        return source

    def read_dwg(self, path, source, options):
        assert source in self.sources and source is not self.doc
        assert source.ModelUnitSystem == "mm"
        assert options.ModelUnits == options.LayoutUnits == "mm"
        assert str(path) == str(self.dwg_path)
        self.dwg_reads.append((source, copy.deepcopy(vars(options))))
        if self.failure == "dwg":
            return False
        if self.failure == "empty_dwg":
            return True
        # Multiple points catch loops that transform only the first object.
        for point in (Point(3061395, 1470738, 0), Point(3059395, 1467738, 1000)):
            obj = SceneObject(point)
            source.Objects.objects[obj.Id] = obj
        return True

    def forbidden_static_read(self, *args):
        self.static_reads.append(args)
        raise AssertionError("Generic RhinoDoc.ReadFile is not the DWG plug-in API")

    def execute(self, monkeypatch):
        rhino, geometry, system, drawing = (ModuleType(name) for name in (
            "Rhino", "Rhino.Geometry", "System", "System.Drawing"
        ))
        geometry.Point3d = Point
        geometry.Transform = Affine
        rhino.Geometry = geometry
        rhino.RhinoDoc = SimpleNamespace(
            ReadFile=self.forbidden_static_read, CreateHeadless=self.create_headless)
        rhino.FileIO = SimpleNamespace(
            FileDwgReadOptions=type("FileDwgReadOptions", (), {}),
            FileDwg=SimpleNamespace(Read=self.read_dwg),
        )
        rhino.Display = SimpleNamespace(DisplayModeDescription=SimpleNamespace(FindByName=lambda name: None))
        rhino.UnitSystem = SimpleNamespace(Meters="meters", Millimeters="mm")
        rhino.DocObjects = SimpleNamespace(
            Layer=Layer, Material=type("Material", (), {"MaxShine": 255.0}),
            ObjectEnumeratorSettings=ObjectEnumeratorSettings,
        )
        drawing.Color = SimpleNamespace(FromArgb=lambda *args: args)
        drawing.Size = lambda *args: args
        drawing.Imaging = SimpleNamespace(ImageFormat=SimpleNamespace(Png="png"))
        system.Drawing = drawing
        system.Guid = SimpleNamespace(Empty=UUID(int=0))
        modules = {"Rhino": rhino, "Rhino.Geometry": geometry, "System": system,
                   "System.Drawing": drawing, "scriptcontext": SimpleNamespace(doc=self.doc)}
        for name, module in modules.items():
            monkeypatch.setitem(__import__("sys").modules, name, module)
        namespace = {"__file__": str(SCRIPT), "__name__": "rhino_compatibility_test"}
        exec(compile(SCRIPT.read_text(encoding="utf-8-sig"), str(SCRIPT), "exec"), namespace)
        # Execute the real entry function, with real filesystem operations confined
        # to pytest's directory. Production caches and model assets are never used.
        namespace.update(_HERE=str(self.root), _DWG_PATH=str(self.dwg_path),
                         _DETAILED_3DM=str(self.model_path), _FALLBACK_3DM=str(self.model_path))
        self.namespace, self.rhino = namespace, rhino
        try:
            namespace["run_in_rhino"]()
        except (RuntimeError, IOError, ValueError) as error:
            return error
        return None


def assert_original_preserved(harness):
    assert harness.objects.objects[harness.original.Id] is harness.original
    assert (harness.original.point.X, harness.original.point.Y, harness.original.point.Z) == (10, 5, -1)
    assert vars(harness.original.Attributes) == harness.original_attributes
    assert vars(harness.materials[0]) == harness.original_material
    assert not harness.objects.transforms
    assert not harness.objects.attribute_edits
    assert not harness.static_reads


def test_dwg_uses_independent_mm_document_and_metre_cache(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    assert len(harness.dwg_reads) == len(harness.sources) == 1
    source = harness.sources[0]
    assert harness.dwg_reads == [(source, {"ModelUnits": "mm", "LayoutUnits": "mm"})]
    assert source.adjustments == [("mm", False), ("meters", False)]
    assert source.disposed and source.dispose_count == 1
    assert harness.doc.adjustments == []
    assert len(harness.save_attempts) == 1
    path = Path(harness.save_attempts[0])
    assert path.parent == tmp_path / "_dwg_cache"
    assert re.fullmatch(r"ABCD_aligned_[0-9a-f]{16}\.3dm", path.name)
    signature = json.dumps({
        "schema": 2, "source": os.path.normcase(os.path.abspath(harness.dwg_path)),
        "size": harness.dwg_path.stat().st_size, "modified": harness.dwg_path.stat().st_mtime,
        "origin_mm": (3059395.0, 1467738.0, 0.0), "scale": 0.001,
    }, sort_keys=True)
    fingerprint = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]
    assert path.name == "ABCD_aligned_{}.3dm".format(fingerprint)
    units, layers, objects, tolerance = harness.cache_snapshots[str(path)]
    assert units == "meters" and tolerance == 0.001
    assert harness.import_attempts == [str(path)]
    aligned_layer = harness.doc.Layers.FindName("L0_DWG_Aligned_ABCD")
    assert aligned_layer.IsVisible is False
    assert next(layer for layer in layers if layer.Name == aligned_layer.Name).IsVisible is False
    assert all(obj.Attributes.GetUserString("liushang_dwg_aligned") == "1" for obj in objects)
    assert_original_preserved(harness)


def test_layer_changes_ensure_private_copy_and_use_explicit_document_tables(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    source = harness.sources[0]
    assert [entry["stage"] for entry in source.Layers.modifications] == ["source_hide"]
    assert [entry["stage"] for entry in harness.doc.Layers.modifications] == [
        "destination_hide", "material_modify"]
    source_change = source.Layers.modifications[0]
    destination_change, material_change = harness.doc.Layers.modifications
    assert source_change["before"] == (True, -1)
    assert source_change["requested"] == (False, -1)
    assert destination_change["before"] == destination_change["requested"] == (False, -1)
    assert material_change["before"] == (True, -1)
    assert material_change["requested"] == (True, 1)
    assert all(entry["ensure_private_calls"] == 1 for entry in (
        source_change, destination_change, material_change))
    assert not hasattr(Layer, "Duplicate"), "Do not invent a RhinoCommon Layer API"
    assert all(entry["quiet"] is True and entry["success"] for entry in (
        source_change, destination_change, material_change))
    assert_original_preserved(harness)


@pytest.mark.parametrize("failure,message", [
    ("source_hide", "Could not hide the aligned DWG reference layer"),
    ("destination_hide", "Could not hide the imported DWG reference layer"),
    ("material_modify", "Could not commit layer material"),
])
def test_layer_modify_failure_stops_without_done(monkeypatch, tmp_path, capsys, failure, message):
    harness = RhinoHarness(tmp_path, failure=failure)
    error = harness.execute(monkeypatch)
    assert isinstance(error, RuntimeError)
    assert message in str(error)
    assert "[Done]" not in capsys.readouterr().out
    assert not harness.saved and harness.capture_count == 0
    assert len(harness.sources) == 1
    source = harness.sources[0]
    assert source.disposed and source.dispose_count == 1
    table = source.Layers if failure == "source_hide" else harness.doc.Layers
    failed = table.modifications[-1]
    assert failed["stage"] == failure and failed["success"] is False
    actual = table[failed["index"]]
    assert (actual.IsVisible, actual.RenderMaterialIndex) == failed["before"]
    if failure == "source_hide":
        assert not harness.save_attempts and not harness.import_attempts
        assert not list((tmp_path / "_dwg_cache").glob("*.3dm"))
        assert not harness.doc.Layers.modifications
    else:
        assert len(harness.save_attempts) == len(harness.import_attempts) == 1
    assert_original_preserved(harness)


def test_transform_uses_original_guid_and_attributes_use_returned_guid(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    source = harness.sources[0]
    assert len(source.Objects.transforms) == 2
    old_ids = {old for old, new, transform in source.Objects.transforms}
    new_ids = {new for old, new, transform in source.Objects.transforms}
    assert old_ids.isdisjoint(new_ids)
    assert new_ids == set(source.Objects.attribute_edits) == set(source.Objects.objects)
    for old, new, transform in source.Objects.transforms:
        assert transform.scale == 0.001
        assert transform.translation == pytest.approx((-3059.395, -1467.738, 0))
    aligned = [obj for obj in harness.objects.objects.values() if obj.Id != harness.original.Id]
    assert len(aligned) == 2
    for actual, expected in zip(
            sorted((o.point.X, o.point.Y, o.point.Z) for o in aligned),
            [(0, 0, 1), (2, 3, 0)]):
        assert actual == pytest.approx(expected)
    assert_original_preserved(harness)


def test_detailed_object_material_survives_layer_palette_application(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    assert_original_preserved(harness)
    assert len(harness.saved) == 2
    layer = harness.doc.Layers.FindName("L3_Kinetic_Showcases")
    assert harness.materials[layer.RenderMaterialIndex].Name == "UltraClear_Showcase_Glass"


@pytest.mark.parametrize("failure,source_count", [
    ("import", 0), ("dwg", 1), ("empty_dwg", 1), ("transform", 1),
    ("attributes", 1), ("save", 1), ("cacheimport", 1),
    ("empty_cacheimport", 1), ("capture", 1), ("second_capture", 1), ("bitmap_save", 1),
])
def test_failures_never_report_full_completion(monkeypatch, tmp_path, capsys, failure, source_count):
    harness = RhinoHarness(tmp_path, failure=failure)
    error = harness.execute(monkeypatch)
    output = capsys.readouterr().out
    assert "[Done]" not in output, "Failure was reported as full success: " + failure
    assert isinstance(error, (RuntimeError, IOError)), "Failure must propagate: " + failure
    expected_errors = {
        "import": "Rhino could not import model",
        "dwg": "Rhino DWG plug-in could not read",
        "empty_dwg": "DWG import produced no objects",
        "transform": "DWG object transform failed",
        "attributes": "Could not set attributes on a transformed DWG object",
        "save": "Could not save aligned DWG reference",
        "cacheimport": "Rhino could not import model",
        "empty_cacheimport": "Import produced no objects",
        "capture": "Viewport capture failed",
        "second_capture": "Viewport capture failed",
        "bitmap_save": "mock bitmap write failed",
    }
    assert expected_errors[failure] in str(error), "Did not reach the intended failure stage"
    assert harness.dwg_path.read_bytes() == b"test DWG placeholder"
    assert len(harness.sources) == source_count
    assert all(source.disposed and source.dispose_count == 1 for source in harness.sources)
    assert_original_preserved(harness)
    if failure in ("dwg", "empty_dwg", "transform", "attributes", "save"):
        assert not harness.import_attempts
        assert not harness.saved
        assert not list((tmp_path / "_dwg_cache").glob("*.3dm"))


def test_hidden_cache_objects_are_detected_after_successful_import(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    assert list(harness.objects) == [harness.original], "Default enumeration must omit hidden reference"
    all_objects = list(harness.namespace["_document_objects"](harness.doc, harness.rhino))
    aligned = [obj for obj in all_objects
               if obj.Attributes.GetUserString("liushang_dwg_aligned") == "1"]
    assert len(aligned) == 2 and len(all_objects) == 3
    assert all(not harness.doc.Layers[obj.Attributes.LayerIndex].IsVisible for obj in aligned)
    expected = {"NormalObjects": True, "LockedObjects": True, "HiddenObjects": True,
                "IdefObjects": False, "DeletedObjects": False}
    for document in [harness.doc] + harness.sources:
        assert document.Objects.enumerations
        assert all(settings == expected for settings in document.Objects.enumerations)
    assert len(harness.saved) == 2
    assert_original_preserved(harness)


def test_hidden_scene_and_reference_are_reused_on_rerun(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    layer = harness.doc.Layers[0]
    layer.EnsurePrivateCopy()
    layer.IsVisible = False
    assert harness.doc.Layers.Modify(layer, layer.Index, True)
    assert list(harness.objects) == []
    original_ids = set(harness.objects.objects)
    assert harness.execute(monkeypatch) is None
    assert set(harness.objects.objects) == original_ids
    assert len(harness.import_attempts) == len(harness.dwg_reads) == len(harness.sources) == 1
    assert_original_preserved(harness)


@pytest.mark.parametrize("hidden_by", ["layer", "object"])
def test_non_metre_document_with_only_hidden_objects_rejects_unit_change(
        monkeypatch, tmp_path, capsys, hidden_by):
    harness = RhinoHarness(tmp_path)
    harness.doc.ModelUnitSystem = "mm"
    if hidden_by == "layer":
        layer = harness.doc.Layers[0]
        layer.EnsurePrivateCopy()
        layer.IsVisible = False
        assert harness.doc.Layers.Modify(layer, layer.Index, True)
    else:
        harness.original.IsHidden = True
    assert list(harness.objects) == []
    error = harness.execute(monkeypatch)
    assert isinstance(error, RuntimeError)
    assert "(metres) and run again" in str(error)
    assert "[Done]" not in capsys.readouterr().out
    assert harness.doc.ModelUnitSystem == "mm" and harness.doc.adjustments == []
    assert not harness.import_attempts and not harness.sources and not harness.saved
    assert_original_preserved(harness)


def test_hidden_and_locked_source_dwg_objects_are_both_transformed(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    read_dwg = harness.read_dwg

    def read_with_hidden_and_locked_objects(path, source, options):
        result = read_dwg(path, source, options)
        hidden, locked = list(source.Objects.objects.values())
        hidden.IsHidden = True
        locked.IsLocked = True
        assert list(source.Objects) == []
        return result

    monkeypatch.setattr(harness, "read_dwg", read_with_hidden_and_locked_objects)
    assert harness.execute(monkeypatch) is None
    assert len(harness.sources[0].Objects.transforms) == 2
    assert len(harness.objects.objects) == 3
    assert harness.sources[0].dispose_count == 1
    assert_original_preserved(harness)


def test_explicit_enumeration_includes_locked_but_excludes_deleted_and_idef(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    locked, deleted, definition = [SceneObject(Point()) for _ in range(3)]
    locked.IsLocked = True
    deleted.IsDeleted = True
    definition.IsInstanceDefinitionGeometry = True
    for obj in (locked, deleted, definition):
        harness.objects.objects[obj.Id] = obj
    objects = list(harness.namespace["_document_objects"](harness.doc, harness.rhino))
    assert locked in objects and deleted not in objects and definition not in objects
    assert locked not in list(harness.objects)


def test_rerun_reuses_existing_scene_and_aligned_dwg(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    object_ids = set(harness.objects.objects)
    material_count = len(harness.materials)
    assert harness.execute(monkeypatch) is None
    assert set(harness.objects.objects) == object_ids
    assert len(harness.sources) == len(harness.dwg_reads) == len(harness.import_attempts) == 1
    assert len(harness.sources[0].Objects.transforms) == 2
    assert len(harness.materials) == material_count


def test_saved_cache_reused_in_fresh_destination(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    harness.doc.Objects.objects = {harness.original.Id: harness.original}
    assert harness.execute(monkeypatch) is None
    assert len(harness.sources) == len(harness.dwg_reads) == len(harness.save_attempts) == 1
    assert len(harness.import_attempts) == 2
    assert harness.import_attempts[0] == harness.import_attempts[1]
    assert_original_preserved(harness)


def test_existing_cache_import_failure_is_visible_without_reopening_source(monkeypatch, tmp_path, capsys):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    capsys.readouterr()
    harness.doc.Objects.objects = {harness.original.Id: harness.original}
    harness.failure = "cacheimport"
    error = harness.execute(monkeypatch)
    assert isinstance(error, RuntimeError)
    assert "Rhino could not import model" in str(error)
    assert "[Done]" not in capsys.readouterr().out
    assert len(harness.sources) == len(harness.dwg_reads) == 1
    assert harness.sources[0].dispose_count == 1
    assert len(harness.import_attempts) == 2
    assert_original_preserved(harness)


@pytest.mark.parametrize("operation", ["read_dwg", "Transform", "ModifyAttributes", "SaveAs"])
def test_source_disposed_even_when_native_api_raises(monkeypatch, tmp_path, capsys, operation):
    harness = RhinoHarness(tmp_path)

    def native_error(*args):
        raise RuntimeError("native API exception: " + operation)

    if operation == "read_dwg":
        monkeypatch.setattr(harness, operation, native_error)
    else:
        monkeypatch.setattr(Document if operation == "SaveAs" else ObjectTable, operation, native_error)
    error = harness.execute(monkeypatch)
    assert isinstance(error, RuntimeError)
    assert str(error) == "native API exception: " + operation
    assert "[Done]" not in capsys.readouterr().out
    assert len(harness.sources) == 1
    assert harness.sources[0].disposed and harness.sources[0].dispose_count == 1
    assert not harness.import_attempts
    assert_original_preserved(harness)


def test_changed_source_fingerprint_rebuilds_cache(monkeypatch, tmp_path):
    harness = RhinoHarness(tmp_path)
    assert harness.execute(monkeypatch) is None
    harness.doc.Objects.objects = {harness.original.Id: harness.original}
    harness.dwg_path.write_bytes(b"changed DWG placeholder with a different size")
    assert harness.execute(monkeypatch) is None
    assert len(harness.dwg_reads) == len(harness.save_attempts) == 2
    assert harness.save_attempts[0] != harness.save_attempts[1]
    assert all(source.dispose_count == 1 for source in harness.sources)


def test_entry_script_compiles_and_imports_in_installed_ironpython():
    powershell = shutil.which("powershell.exe")
    rhino_system = Path(r"D:\Rhino 8\System")
    if not powershell or not (rhino_system / "IronPython.dll").exists():
        pytest.skip("Installed Rhino 8 IronPython is required for this integration test")
    command = r'''
$ErrorActionPreference = "Stop"
$systemPath = $env:RHINO_COMPAT_SYSTEM
foreach ($assembly in @("Microsoft.Scripting.dll", "Microsoft.Dynamic.dll", "IronPython.dll")) {
    [Reflection.Assembly]::LoadFrom((Join-Path $systemPath $assembly)) | Out-Null
}
$engine = [IronPython.Hosting.Python]::CreateEngine()
$paths = $engine.GetSearchPaths()
$paths.Add((Join-Path (Split-Path $systemPath) 'Plug-ins\IronPython\Lib'))
$paths.Add($systemPath)
$engine.SetSearchPaths($paths)
$scope = $engine.CreateScope()
$scope.SetVariable('__name__', 'rhino_compatibility_check')
$scope.SetVariable('__file__', $env:RHINO_COMPAT_SCRIPT)
$compiled = $engine.CreateScriptSourceFromFile($env:RHINO_COMPAT_SCRIPT).Compile()
$compiled.Execute($scope)
Write-Output 'IRONPYTHON_IMPORT_OK'
'''
    environment = dict(os.environ, RHINO_COMPAT_SYSTEM=str(rhino_system), RHINO_COMPAT_SCRIPT=str(SCRIPT))
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True, env=environment, timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert b"IRONPYTHON_IMPORT_OK" in result.stdout
