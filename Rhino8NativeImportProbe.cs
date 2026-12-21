using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using Rhino;
using Rhino.FileIO;
using Rhino.Runtime.InProcess;
using IronPython.Hosting;

public static class Rhino8NativeImportProbe
{
    private static string rhinoSystem;
    private static bool captureViews;

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool SetDllDirectory(string path);

    [STAThread]
    public static int Main(string[] arguments)
    {
        rhinoSystem = arguments[0];
        captureViews = arguments.Length > 3 && arguments[3] == "capture";
        SetDllDirectory(rhinoSystem);
        Environment.SetEnvironmentVariable("PATH", rhinoSystem + ";" + Environment.GetEnvironmentVariable("PATH"));
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs requested)
        {
            string filePath = Path.Combine(rhinoSystem, new AssemblyName(requested.Name).Name + ".dll");
            return File.Exists(filePath) ? Assembly.LoadFrom(filePath) : null;
        };
        return RunProbe(arguments[1], arguments[2]);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static int RunProbe(string drawingPath, string reportPath)
    {
        Dictionary<string, object> result = new Dictionary<string, object>();
        result["success"] = false;
        result["stage"] = "initializing";
        try
        {
            string sourceHash = HashFile(drawingPath);
            result["source_dwg_sha256"] = sourceHash;
            using (RhinoCore core = new RhinoCore(new string[] { "/nosplash", "/notemplate" }, WindowStyle.NoWindow))
            using (RhinoDoc document = RhinoDoc.CreateHeadless(null))
            {
                result["stage"] = "reading_dwg";
                result["rhino_version"] = RhinoApp.Version.ToString();
                document.AdjustModelUnitSystem(UnitSystem.Millimeters, false);
                FileDwgReadOptions options = new FileDwgReadOptions();
                options.ModelUnits = UnitSystem.Millimeters;
                options.LayoutUnits = UnitSystem.Millimeters;
                bool read = FileDwg.Read(drawingPath, document, options);
                int count = 0;
                foreach (var obj in DocumentObjects(document)) { count++; }
                result["read_returned"] = read;
                result["object_count"] = count;
                result["model_units"] = document.ModelUnitSystem.ToString();
                result["success"] = read && count > 0;
                result["stage"] = "running_production_entry_helpers";
                VerifyEntryScript(reportPath, document, result);
                result["source_dwg_unchanged"] = sourceHash == HashFile(drawingPath);
                result["success"] = (bool)result["success"] && (bool)result["source_dwg_unchanged"];
                result["stage"] = "completed";
            }
        }
        catch (Exception exception)
        {
            result["success"] = false;
            result["error"] = exception.ToString();
        }
        string json = new JavaScriptSerializer().Serialize(result);
        File.WriteAllText(reportPath, json, new System.Text.UTF8Encoding(false));
        Console.WriteLine(json);
        return (bool)result["success"] ? 0 : 1;
    }

    private static void VerifyEntryScript(string reportPath, RhinoDoc original, Dictionary<string, object> result)
    {
        var engine = Python.CreateEngine();
        var searchPaths = engine.GetSearchPaths();
        searchPaths.Add(Path.Combine(Path.GetDirectoryName(rhinoSystem), "Plug-ins", "IronPython", "Lib"));
        searchPaths.Add(rhinoSystem);
        engine.SetSearchPaths(searchPaths);
        engine.Runtime.LoadAssembly(typeof(RhinoDoc).Assembly);
        engine.Runtime.LoadAssembly(typeof(System.Drawing.Color).Assembly);
        var scope = engine.CreateScope();
        string entryPath = Path.Combine(Path.GetDirectoryName(reportPath), "rhino8_import_align_and_capture.py");
        scope.SetVariable("__name__", "rhino_native_import_verification");
        scope.SetVariable("__file__", entryPath);
        engine.CreateScriptSourceFromFile(entryPath).Execute(scope);
        using (RhinoDoc destination = RhinoDoc.CreateHeadless(null))
        {
            destination.AdjustModelUnitSystem(UnitSystem.Meters, false);
            scope.SetVariable("document", destination);
            engine.Execute("import Rhino\nimport System.Drawing as drawing\n_ensure_scene(document, Rhino)", scope);
            int sceneCount = CountObjects(destination);
            result["scene_objects"] = sceneCount;
            Dictionary<Guid, string> sceneMaterials = new Dictionary<Guid, string>();
            foreach (var obj in DocumentObjects(destination))
                sceneMaterials[obj.Id] = MaterialSignature(obj);
            engine.Execute("_align_dwg(document, Rhino, drawing)", scope);
            int combinedCount = CountObjects(destination);
            result["combined_objects"] = combinedCount;
            result["reference_objects"] = combinedCount - sceneCount;
            result["combined_units"] = destination.ModelUnitSystem.ToString();
            engine.Execute("_ensure_scene(document, Rhino)\n_align_dwg(document, Rhino, drawing)\n_apply_layer_materials(document, Rhino, drawing)", scope);
            result["repeat_did_not_duplicate"] = CountObjects(destination) == combinedCount;
            result["active_view_available"] = destination.Views.ActiveView != null;
            var referenceLayer = destination.Layers.FindName("L0_DWG_Aligned_ABCD");
            bool hidden = referenceLayer != null && !referenceLayer.IsVisible;
            result["reference_layer_hidden"] = hidden;
            bool materialsPreserved = true;
            foreach (var entry in sceneMaterials)
            {
                var obj = destination.Objects.FindId(entry.Key);
                if (obj == null || MaterialSignature(obj) != entry.Value) materialsPreserved = false;
            }
            result["scene_object_materials_preserved"] = materialsPreserved;
            var expectedBounds = Rhino.Geometry.BoundingBox.Empty;
            foreach (var obj in DocumentObjects(original))
                expectedBounds.Union(obj.Geometry.GetBoundingBox(true));
            var expectedTransform = Rhino.Geometry.Transform.Scale(Rhino.Geometry.Point3d.Origin, 0.001)
                * Rhino.Geometry.Transform.Translation(-3059395.0, -1467738.0, 0.0);
            expectedBounds.Transform(expectedTransform);
            var actualBounds = Rhino.Geometry.BoundingBox.Empty;
            int markedCount = 0;
            foreach (var obj in DocumentObjects(destination))
            {
                if (obj.Attributes.GetUserString("liushang_dwg_aligned") != "1") continue;
                markedCount++;
                actualBounds.Union(obj.Geometry.GetBoundingBox(true));
            }
            result["marked_reference_objects"] = markedCount;
            result["expected_reference_bounds_m"] = BoundsArray(expectedBounds);
            result["actual_reference_bounds_m"] = BoundsArray(actualBounds);
            bool correctlyTransformed = expectedBounds.IsValid && actualBounds.IsValid
                && expectedBounds.Min.DistanceTo(actualBounds.Min) < 0.000001
                && expectedBounds.Max.DistanceTo(actualBounds.Max) < 0.000001;
            result["reference_transform_applied_exactly_once"] = correctlyTransformed;
            result["success"] = (bool)result["success"] && sceneCount > 0
                && combinedCount > sceneCount && CountObjects(destination) == combinedCount
                && destination.ModelUnitSystem == UnitSystem.Meters && hidden
                && materialsPreserved && correctlyTransformed && markedCount == (int)result["object_count"];
            result["import_verified"] = (bool)result["success"];
            result["capture_requested"] = captureViews;
            result["capture_verified"] = false;
            result["capture_status"] = "not_requested";
            if (captureViews)
            {
                result["stage"] = "capturing_production_views";
                result["capture_status"] = "attempted";
                engine.Execute("native_captures = _capture_views(document, Rhino, drawing)\nnative_capture_count = len(native_captures)", scope);
                int captureCount = scope.GetVariable<int>("native_capture_count");
                result["capture_count"] = captureCount;
                result["capture_verified"] = captureCount == 2;
                result["capture_status"] = captureCount == 2 ? "completed" : "incomplete";
                result["success"] = (bool)result["success"] && captureCount == 2;
            }
        }
    }

    private static string MaterialSignature(Rhino.DocObjects.RhinoObject obj)
    {
        return obj.Attributes.MaterialSource.ToString() + "|" + obj.Attributes.MaterialIndex.ToString();
    }

    private static double[] BoundsArray(Rhino.Geometry.BoundingBox bounds)
    {
        return new double[] { bounds.Min.X, bounds.Min.Y, bounds.Min.Z, bounds.Max.X, bounds.Max.Y, bounds.Max.Z };
    }

    private static string HashFile(string path)
    {
        using (var stream = File.OpenRead(path))
        using (var hash = SHA256.Create())
            return BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }

    private static int CountObjects(RhinoDoc document)
    {
        int count = 0;
        foreach (var obj in DocumentObjects(document)) { count++; }
        return count;
    }

    private static IEnumerable<Rhino.DocObjects.RhinoObject> DocumentObjects(RhinoDoc document)
    {
        var settings = new Rhino.DocObjects.ObjectEnumeratorSettings();
        settings.NormalObjects = true;
        settings.LockedObjects = true;
        settings.HiddenObjects = true;
        settings.IdefObjects = false;
        settings.DeletedObjects = false;
        return document.Objects.GetObjectList(settings);
    }
}
