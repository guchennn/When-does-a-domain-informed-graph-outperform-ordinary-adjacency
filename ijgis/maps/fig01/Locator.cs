using System;
using System.IO;
using System.Runtime.InteropServices;
using ESRI.ArcGIS;
using ESRI.ArcGIS.esriSystem;
using ESRI.ArcGIS.Carto;
using ESRI.ArcGIS.Display;
using ESRI.ArcGIS.Geometry;
using ESRI.ArcGIS.Geodatabase;
using ESRI.ArcGIS.DataSourcesFile;
using Path=System.IO.Path;

class Locator {
 [DllImport("user32.dll")] static extern IntPtr GetDesktopWindow();
 static IMapDocument doc;
 static IGraphicsContainer gc;
 static IFeatureWorkspace workspace;
 static double H,W;
 static string output;
 const string ink="111111";
 static IColor rgb(string x) {
   IRgbColor col=new RgbColorClass();
   col.Red=Convert.ToInt32(x.Substring(0,2),16);col.Green=Convert.ToInt32(x.Substring(2,2),16);
   col.Blue=Convert.ToInt32(x.Substring(4,2),16);col.Transparency=255;return col;
 }
 static IPoint point(double x,double y) {IPoint p=new PointClass();p.PutCoords(x/10,(H-y)/10);return p;}
 static IEnvelope box(double x,double y,double w,double h) {
    IEnvelope b=new EnvelopeClass();b.PutCoords(x/10,(H-y-h)/10,(x+w)/10,(H-y)/10);return b;
 }
 static void place(object element,IGeometry shape,string id) {
   IElement e=(IElement)element; e.Geometry=shape; ((IElementProperties)e).Name=id;gc.AddElement(e,0);
 }
 static void text(string name,double x,double y,double pt,bool bold=false,int align=0,double angle=0,string family="Times New Roman",string col=ink) {
   var tf=new TextSymbolClass() as ITextSymbol;
   stdole.IFontDisp ft=(stdole.IFontDisp)new stdole.StdFontClass();
   ft.Name=family;ft.Bold=bold;tf.Font=ft;tf.Size=pt;tf.Color=rgb(col);
   tf.HorizontalAlignment=align==0?esriTextHorizontalAlignment.esriTHACenter:(align==1?esriTextHorizontalAlignment.esriTHALeft:esriTextHorizontalAlignment.esriTHARight);
   tf.VerticalAlignment=esriTextVerticalAlignment.esriTVACenter;tf.Angle=angle;
   ITextElement tx=new TextElementClass();tx.Text=name;tx.Symbol=tf;
   place(tx,point(x,y),name);
 }
 static ISymbol lineStyle(string hex,double size) {
   ISimpleLineSymbol s=new SimpleLineSymbolClass();s.Style=esriSimpleLineStyle.esriSLSSolid;s.Width=size;s.Color=rgb(hex);return (ISymbol)s;
 }
 static ISymbol shade(string fill,string outline,double width) {
   ISimpleFillSymbol s=new SimpleFillSymbolClass();s.Color=rgb(fill);s.Style=esriSimpleFillStyle.esriSFSSolid;
   s.Outline=width<=0?null:(ILineSymbol)lineStyle(outline,width);return (ISymbol)s;
 }
 static void line(double x,double y,double x1,double y1,double size,string c=ink) {
   IPolyline p=new PolylineClass();p.FromPoint=point(x,y);p.ToPoint=point(x1,y1);
   ILineElement e=new LineElementClass();e.Symbol=(ILineSymbol)lineStyle(c,size);place(e,p,"Line");
 }
 static void start(string name,double width,double height) {
   W=width;H=height;
   doc=new MapDocumentClass();string file=Path.Combine(output,name+".mxd");
   if(File.Exists(file))File.Move(file,Path.Combine(Directory.GetParent(output).FullName,name+"_"+Guid.NewGuid().ToString("N")+".mxd"));
   doc.New(file);IPageLayout pl=doc.PageLayout;
   ((IActiveView)pl).Activate(GetDesktopWindow().ToInt32());
   gc=(IGraphicsContainer)pl;
   pl.Page.Units=esriUnits.esriCentimeters;
   pl.Page.PutCustomSize(W/10,H/10);
 }
 static void save() {
   doc.SetActiveView((IActiveView)doc.PageLayout);doc.Save(true,true);
   doc.Close();Marshal.FinalReleaseComObject(doc);doc=null;gc=null;
 }
 static void rect(double x,double y,double w,double h,string fill,string stroke="35302C",double border=.26) {
   IRectangleElement item=new RectangleElementClass();
   ((IFillShapeElement)item).Symbol=(IFillSymbol)shade(fill,stroke,border);
   place(item,box(x,y,w,h),"Swatch");
 }
 static void vane(IPoint a,IPoint b,IPoint c,string color){
   IPointCollection pc=new PolygonClass();object miss=Type.Missing;
   foreach(IPoint pt in new IPoint[]{a,b,c,a})pc.AddPoint(pt,ref miss,ref miss);
   IFillShapeElement f=new PolygonElementClass();f.Symbol=(IFillSymbol)shade(color,"000000",.48);
   place(f,(IGeometry)pc,"Grid north");
 }
 static void compass(double x,double y,double size=1) {
   text("N",x,y,7.15*size,false,0,0,"Arial","000000");
   IPoint tip=point(x,y+1.8*size),basept=point(x,y+5.78*size);
   vane(tip,basept,point(x-1.85*size,y+8*size),"000000");
   vane(tip,point(x+1.85*size,y+8*size),basept,"FFFFFF");
 }
 // The two terrain panels use a quarter, a quarter and a half in black, white and black.
 static void scale(double x,double y,double units,int km) {
    double w=1000.0*km/units;
    const double h=.588;
    rect(x,y,w/4,h,"161616","151515",.17);
    rect(x+w/4,y,w/4,h,"FFFFFF","151515",.17);
    rect(x+w/2,y,w/2,h,"161616","151515",.17);
    foreach(int t in new int[]{0,1,2,4})
        text((km*t/4).ToString(),x+w*t/4,y-1.36,3.79,false,0,0,"Times New Roman","161616");
    text("km",x+w+2.5,y-1.36,3.79,false,1,0,"Times New Roman","161616");
 }
 static void feature(IMap map,string file,string name,ISymbol sym){
   IFeatureLayer layer=new FeatureLayerClass();
   layer.Name=name;
   layer.FeatureClass=workspace.OpenFeatureClass(file);
   ISimpleRenderer renderer=new SimpleRendererClass();renderer.Symbol=sym;
   ((IGeoFeatureLayer)layer).Renderer=(IFeatureRenderer)renderer;
   map.AddLayer((ILayer)layer);
 }
 static void frame(int idx,string name,double x,double y,double w,double h,double cx,double cy,double units) {
   IMap map=idx==0?doc.get_Map(0):new MapClass();
   map.Name=name;
   IMapFrame frame;
   if(idx==0)frame=(IMapFrame)gc.FindFrame(map);
   else {frame=new MapFrameClass();frame.Map=map;}
   frame.Border=null;frame.Background=null;((IFrameProperties)frame).Shadow=null;
   if(idx==0){((IElement)frame).Geometry=box(x,y,w,h);gc.UpdateElement((IElement)frame);}
   else place(frame,box(x,y,w,h),map.Name);
   feature(map,"province","Provincial boundaries",lineStyle("ADB2B3",.26));
   feature(map,"nation","National outline",lineStyle("353735",.43));
   feature(map,"locations","Study cities",shade("E33B32","A4271E",.45));
   IEnvelope ext=new EnvelopeClass();ext.PutCoords(cx-w*units/2,cy-h*units/2,cx+w*units/2,cy+h*units/2);
   ext.SpatialReference=map.SpatialReference;
   ((IActiveView)map).Extent=ext;frame.MapBounds=ext;frame.ExtentType=esriExtentTypeEnum.esriExtentBounds;
 }
 static void join(double x,double y,double endX,double endY) {
   line(x,y,endX,endY,.36,"565A5D");
 }
 static void build(){
    start("Locator",60,94.095);
    frame(0,"China",0,10,58,70,-210000,3190000,88000);
    compass(4.8,13,.64);
    scale(4.1,67.3,88000,2000);
    join(43.28,31.69,59.6,23);
    join(40.6,38.98,54.75,53.5);
    join(54.75,53.5,59.6,70.8);
    rect(4.1,71.75,2.5,1.65,"E33B32","A4271E",.30);
    text("Study cities",7.75,72.58,5.35,false,1);
    save();
 }
 [STAThread] static int Main(string[] a) {
   try {
     if(!RuntimeManager.Bind(ProductCode.Desktop))throw new Exception("ArcGIS Desktop not available");
     return run(a);
   }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
 }
 static int run(string[] args) {
   output=Path.Combine(args[0],"Locator");
   IAoInitialize ao=new AoInitializeClass();
   if(ao.Initialize(esriLicenseProductCode.esriLicenseProductCodeBasic)!=esriLicenseStatus.esriLicenseCheckedOut)throw new Exception("ArcGIS license unavailable");
   Console.WriteLine(ao.InitializedProduct());
   IMapDocument warmup=new MapDocumentClass();warmup.New(Path.Combine(args[0],"layout_"+Guid.NewGuid().ToString("N")+".mxd"));((IActiveView)warmup.PageLayout).Activate(GetDesktopWindow().ToInt32());
   IWorkspaceFactory factory=(IWorkspaceFactory)Activator.CreateInstance(Type.GetTypeFromProgID("esriDataSourcesFile.ShapefileWorkspaceFactory"));
   string inpath=Path.GetFullPath(Path.Combine(output,"data"));
   Console.WriteLine(inpath+" "+Directory.Exists(inpath)+" factory="+factory.IsWorkspace(inpath));
   Environment.CurrentDirectory=output;

   workspace=(IFeatureWorkspace)factory.OpenFromFile(inpath,0);
   warmup.Close();
   build();

   Marshal.FinalReleaseComObject(workspace);workspace=null;
   ao.Shutdown();return 0;
 }
}
