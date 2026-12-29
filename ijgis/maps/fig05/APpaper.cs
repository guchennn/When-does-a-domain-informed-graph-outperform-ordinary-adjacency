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

class APpaper {
 [DllImport("user32.dll")] static extern IntPtr GetDesktopWindow();
 static IMapDocument doc;
 static IGraphicsContainer gc;
 static IFeatureWorkspace workspace;
 static double H,W;
 static string output;
 const string ink="111111";
 static string[] ramp={"FFFFFF","DC7551","F2AA78","FBE1BB","D3ECF5","87C4DF","438FB8"};
 static string[] labels={"No records","Below -0.005","-0.005 to -0.001","-0.001 to 0","0 to 0.001","0.001 to 0.005","0.005 and above"};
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
 static void scale(double x,double y,double units,int km,double size=1) {
   double wid=1000.0*km/units;
   line(x,y,x+wid,y,.63*size);
   for(int j=0;j<3;j++) {
     double dx=x+wid*j/2;
     line(dx,y,dx,y-2.55*size,.64*size);
     text((j*km/2).ToString(),dx,y-4.72*size,8.65*size);
   }
   text("km",x+wid+2.45*size,y-4.72*size,8.65*size,false,1);
 }
 static void zones(IMap map,string tag,int group) {
   IFeatureLayer z=new FeatureLayerClass();
   z.FeatureClass=workspace.OpenFeatureClass(tag+"zones");
   // The original multipart study extent is retained on disk and in the underlying data.
   if(tag=="bj_") ((IFeatureLayerDefinition)z).DefinitionExpression="uid <> 175";
   z.Name="AP contribution (pp), "+new string[]{"0 edges","1 edge","2 or more edges"}[group];
   IUniqueValueRenderer r=new UniqueValueRendererClass();
   r.FieldCount=1;r.set_Field(0,"class"+group);r.UseDefaultSymbol=false;
   for(int j=0;j<ramp.Length;j++){
     string v=j.ToString();
     r.AddValue(v,z.Name,shade(ramp[j],j==0?"9B9995":"79746F",j==0?.205:.235));
     r.set_Label(v,labels[j]);
   }
   ((IGeoFeatureLayer)z).Renderer=(IFeatureRenderer)r;map.AddLayer((ILayer)z);
   IFeatureLayer border=new FeatureLayerClass();border.Name="Study area";
   border.FeatureClass=workspace.OpenFeatureClass(tag+"outline");
   ISimpleRenderer edge=new SimpleRendererClass();edge.Symbol=lineStyle("605D59",.355);
   ((IGeoFeatureLayer)border).Renderer=(IFeatureRenderer)edge;map.AddLayer((ILayer)border);
 }
 static double panel(int idx,bool bj,int group,double x,double y,double w,double h) {
   string city=bj?"Beijing":"Zhengzhou";string tag=bj?"bj_":"zz_";
   IMap map=idx==0?doc.get_Map(0):new MapClass();
   map.Name=city+" "+group;
   IMapFrame frame;
   if(idx==0)frame=(IMapFrame)gc.FindFrame(map);
   else {frame=new MapFrameClass();frame.Map=map;}
   frame.Border=null;frame.Background=null;((IFrameProperties)frame).Shadow=null;
   if(idx==0){((IElement)frame).Geometry=box(x,y,w,h);gc.UpdateElement((IElement)frame);}
   else place(frame,box(x,y,w,h),map.Name);
   zones(map,tag,group);
   double cx=bj?414452:740642,cy=bj?4407564:3851520;
   double ew=bj?105000:38250,eh=bj?77200:38300;
   double units=Math.Max(ew/w,eh/h);
   IEnvelope ext=new EnvelopeClass();ext.PutCoords(cx-w*units/2,cy-h*units/2,cx+w*units/2,cy+h*units/2);
   ext.SpatialReference=map.SpatialReference;
   ((IActiveView)map).Extent=ext;frame.MapBounds=ext;frame.ExtentType=esriExtentTypeEnum.esriExtentBounds;
   Console.WriteLine(map.Name+" "+map.SpatialReference.FactoryCode+" "+((IActiveView)map).Extent.XMin);
   return units;
 }
 static void legend(double y){
   double x=40.5,w=12.35;
   text("AP contribution (pp)",x+3*w,y-3.0,9.45);
   for(int i=0;i<6;i++)rect(x+i*w,y,w,3.4,ramp[i+1],"686560",.235);
   string[] tick={"−0.005","−0.001","0","0.001","0.005"};
   for(int i=1;i<=5;i++){
     line(x+i*w,y+3.4,x+i*w,y+4.1,.33,"46433F");
     text(tick[i-1],x+i*w,y+6.5,8.45);
   }
   rect(119.0,y,5.45,3.4,"FFFFFF","807E79",.36);
   text("No records",126.0,y+1.7,8.95,false,1);
 }
 static void pair() {
   start("Long_paths",178,91.2);
   double bj=panel(0,true,2,1.0,8.0,90.6,66.8);
   double zz=panel(1,false,2,101.4,8.0,66.8,66.8);
   text("(a) Beijing (2023)",46.3,3.7,10.75);
   text("(b) Zhengzhou (2021)",134.8,3.7,10.75);
   compass(6,12.65,.985);
   compass(96.4,12.65,.985);
   scale(7.2,85.5,bj,20);
   scale(148.1,85.5,zz,10);
   legend(81.1);
   save();
 }
 static void series() {
   start("Path_groups",178,120.2);
   string[] groups={"0 edges","1 edge","≥2 edges"};
   text("Beijing (2023)",3.75,28.6,10,false,0,90);
   text("Zhengzhou (2021)",3.75,75.0,10,false,0,90);
   for(int col=0;col<3;col++) {
     double x=8.2+col*56.55;
     text(groups[col],x+27.55,3.75,10.1);
     double bj=panel(col*2,true,col,x,8.0,55.1,40.6);
     double zz=panel(col*2+1,false,col,x+3.25,53.6,42.5,42.5);
     compass(x+2.95,11.5,.757);
     compass(x+2.95,58.1,.757);
     scale(x+38.7,48.75,bj,20,.878);
     scale(x+38.1,101.15,zz,10,.878);
   }
   legend(110.0);
   save();
 }
 [STAThread] static int Main(string[] a) {
   try {
     if(!RuntimeManager.Bind(ProductCode.Desktop))throw new Exception("ArcGIS Desktop not available");
     return run(a);
   }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
 }
 static int run(string[] args) {
   output=Path.Combine(args[0],"APpaper");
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
   if(args.Length==1 || args[1]=="pair") pair();
   if(args.Length==1 || args[1]=="all") series();
   Marshal.FinalReleaseComObject(workspace);workspace=null;
   ao.Shutdown();return 0;
 }
}