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

class Atlas {
 [DllImport("user32.dll")] static extern IntPtr GetDesktopWindow();
 static IMapDocument doc;
 static IGraphicsContainer gc;
 static IFeatureWorkspace workspace;
 static double H,W;
 static string output;
 const string ink="111111";
 static string[] gains={"EFF8FF","D6EDFF","B2DCFC","8BC7F7","62ADEE","408FDB"};
 static string[] losses={"FFF5D9","FFE7B3","FFD48B","FFBD69","FFA34B","F18332"};
 static string[] signs={"9DC28C","958FBF","B1CACF","C89C91"};
 static string[] rails={"F2DC20","FBBE12","FF9207","EC6503","B94809","800F00"};
 static double[] widths={.40,.56,.76,1.04,1.40,1.85};
 static string[] edgeLabels={"1–4","5–9","10–19","20–39","40–79","≥80"};
 static string[] dirLabels={"D8 above both","D8 below both","Own < D8 < Adj","Adj < D8 < Own"};
 static string[] limits={"< 0.5","0.5 to 1","1 to 1.5","1.5 to 2","2 to 2.5","2.5 or more"};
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
   ILineElement e=new LineElementClass();e.Symbol=(ILineSymbol)lineStyle(c,size);place(e,p,"Scale and orientation");
 }
 static ISymbol marker(string color,double size,bool stroke=true) {
   ISimpleMarkerSymbol s=new SimpleMarkerSymbolClass();s.Style=esriSimpleMarkerStyle.esriSMSCircle;s.Color=rgb(color);s.Size=size;
   s.Outline=stroke;s.OutlineColor=rgb("49452A");s.OutlineSize=0.26;return (ISymbol)s;
 }
 static IFeatureLayer layer(IMap map,string key,string name,ISymbol sym,string query="") {
    IFeatureLayer f=new FeatureLayerClass();
    f.FeatureClass=workspace.OpenFeatureClass(key);f.Name=name;
    if(query!="") ((IFeatureLayerDefinition)f).DefinitionExpression=query;
    ISimpleRenderer r=new SimpleRendererClass();r.Symbol=sym;r.Label=name;
    ((IGeoFeatureLayer)f).Renderer=(IFeatureRenderer)r;
    map.AddLayer((ILayer)f);return f;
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
   place(item,box(x,y,w,h),"Legend swatch");
 }
 static void vane(IPoint a,IPoint b,IPoint c,string color){
   IPointCollection pc=new PolygonClass();object miss=Type.Missing;
   foreach(IPoint pt in new IPoint[]{a,b,c,a})pc.AddPoint(pt,ref miss,ref miss);
   IFillShapeElement f=new PolygonElementClass();f.Symbol=(IFillSymbol)shade(color,"000000",.48);
   place(f,(IGeometry)pc,"Grid north");
 }
 static void compass(double x,double y) {
   text("N",x,y,7.4,false,0,0,"Arial","000000");
   IPoint tip=point(x,y+1.8),basept=point(x,y+5.78);
   vane(tip,basept,point(x-1.91,y+8.2),"000000");
   vane(tip,point(x+1.91,y+8.2),basept,"FFFFFF");
 }
 static void scale(double x,double y,double units,int km) {
   double wid=1000.0*km/units;
   line(x,y,x+wid,y,.76);
   for(int j=0;j<3;j++) {
     double dx=x+wid*j/2;
     line(dx,y,dx,y-2.80,.76);
     text((j*km/2).ToString(),dx,y-4.90,8.45);
   }
   text("km",x+wid+2.47,y-4.90,8.45,false,1);
 }
 static void zones(IMap map,string tag,int metric) {
   IFeatureLayer z=new FeatureLayerClass();
   z.FeatureClass=workspace.OpenFeatureClass(tag+"zones");
   // Hide the detached northwestern zone in these three frames only.
   if(tag=="bj_") ((IFeatureLayerDefinition)z).DefinitionExpression="uid <> 175";
   z.Name=new string[]{"Mean gain in background rank","Mean loss in background rank","Direction against both references"}[metric];
   IUniqueValueRenderer r=new UniqueValueRendererClass();
   string field=new string[]{"gaincode","losscode","kind"}[metric];
   r.FieldCount=1;r.set_Field(0,field);r.UseDefaultSymbol=false;
   string[] ramp=metric==2?signs:(metric==0?gains:losses);
   for(int j=0;j<ramp.Length;j++){
     string v=(j+1).ToString();r.AddValue(v,z.Name,shade(ramp[j],metric==0?"647D93":(metric==1?"976B47":"6B5E54"),.26));
     r.set_Label(v,(metric==2?dirLabels:limits)[j]);
   }
   ((IGeoFeatureLayer)z).Renderer=(IFeatureRenderer)r;map.AddLayer((ILayer)z);
 }
 static void links(IMap map,string tag,int metric){
   string key=metric==0?"adj":"d8";
   layer(map,tag+"outline","Study area",lineStyle("6F6C65",.39));
   for(int j=0;j<6;j++) layer(map,tag+key,edgeLabels[j]+" cross-zone pairs",lineStyle(rails[j],widths[j]),"grade = "+(j+1));
   double size=tag=="bj_"?2.7:4.15;
   layer(map,tag+"nodes"+key,"Connected zones",marker("D2C94F",size));
   layer(map,tag+"nodes"+key,"Zone centres",marker("211F16",size*.28,false));
 }
 static double panel(int idx,bool bj,int metric,bool isNet,double x,double y,double w,double h) {
   string city=bj?"Beijing":"Zhengzhou";string tag=bj?"bj_":"zz_";
   IMap map=idx==0?doc.get_Map(0):new MapClass();
   map.Name=city+" "+(isNet?(metric==0?"Adj":"D8"):new string[]{"gain","loss","references"}[metric]);
   IMapFrame frame;
   if(idx==0)frame=(IMapFrame)gc.FindFrame(map);
   else {frame=new MapFrameClass();frame.Map=map;}
   frame.Border=null;frame.Background=null;((IFrameProperties)frame).Shadow=null;
   if(idx==0){((IElement)frame).Geometry=box(x,y,w,h);gc.UpdateElement((IElement)frame);}
   else place(frame,box(x,y,w,h),map.Name);
   if(isNet)links(map,tag,metric);else zones(map,tag,metric);
   double cx=bj?414452:740642,cy=bj?4407564:3851520;
   double ew=bj?105000:38250,eh=bj?77200:38300;
   double units=Math.Max(ew/w,eh/h);
   IEnvelope ext=new EnvelopeClass();ext.PutCoords(cx-w*units/2,cy-h*units/2,cx+w*units/2,cy+h*units/2);
   ext.SpatialReference=map.SpatialReference;
   ((IActiveView)map).Extent=ext;frame.MapBounds=ext;frame.ExtentType=esriExtentTypeEnum.esriExtentBounds;
   Console.WriteLine(map.Name+" "+map.SpatialReference.FactoryCode+" "+((IActiveView)map).Extent.XMin);
   return units;
 }
 static void zonal() {
    start("Zonal_rank",182,272);
    text("Beijing (2023)",45.5,4.05,11.45);
    text("Zhengzhou (2021)",136.5,4.05,11.45);
    for(int r=0;r<3;r++)for(int c=0;c<2;c++){
      bool bj=c==0;double x=c*91,y=7+r*88;
      double units=panel(r*2+c,bj,r,false,x+1.5,y+1.25,88,68.6);
      text("("+((char)('a'+r))+"-"+(bj?"i":"ii")+")",x+2.1,y+5,10.55,false,1);
      compass(x+5.9,y+12);
      if(r<2){
        text(r==0?"Mean rank gain (pp)":"Mean rank loss (pp)",x+28,y+72.4,9.7);
        double sx=x+5.2,sy=y+78.45,sw=7.6;
        for(int j=0;j<6;j++)rect(sx+j*sw,sy,sw,3.15,(r==0?gains:losses)[j],"646266",.25);
        for(int j=1;j<6;j++)text((j*.5).ToString("0.0",System.Globalization.CultureInfo.InvariantCulture),sx+j*sw,j%2==0?sy-2.1:sy+5.45,8.35);
        scale(x+62.25,sy+3.15,units,bj?20:10);
      }else{
        text("Reference comparison",x+30.35,y+72.4,9.7);
        for(int j=0;j<4;j++){
          double xc=x+5.2+(j/2)*27.5,yc=y+77.75+(j%2)*5.10;
          rect(xc,yc-1.55,5.9,3.15,signs[j]);text(dirLabels[j],xc+7.4,yc,8.1,false,1);
        }
        scale(x+62.25,y+81.60,units,bj?20:10);
      }
    }save();
 }
 static void network() {
   start("Neighbour_links",182,187);
   for(int r=0;r<2;r++)for(int c=0;c<2;c++){
      bool bj=c==0;double x=c*91+1.2,y=r*93.5+1.2,w=88.6,h=91.1;
      double units=panel(r*2+c,bj,r,true,x+2,y+5.6,w-4,64.5);
      line(x,y,x+w,y,.56);line(x,y,x,y+h,.56);line(x+w,y,x+w,y+h,.56);line(x,y+h,x+w,y+h,.56);
      text("("+((char)('a'+r*2+c))+")",x+2.9,y+5.45,10.1,false,1);
      text((bj?"Beijing (2023)":"Zhengzhou (2021)")+"   "+(r==0?"Adj":"D8"),x+w/2,y+4.0,9.7);
      compass(x+w-5.05,y+4.4);
      scale(x+4.15,y+73.7,units,bj?20:10);
      for(int k=0;k<6;k++){
         double xx=x+4.2+(k/2)*27.9,yy=y+79.35+(k%2)*6.3;
         line(xx,yy,xx+9.2,yy,widths[k],rails[k]);
         text(edgeLabels[k],xx+11,yy,9,false,1);
      }
   }save();
 }
 [STAThread] static int Main(string[] a) {
   try {
     if(!RuntimeManager.Bind(ProductCode.Desktop))throw new Exception("ArcGIS Desktop not available");
     return run(a);
   }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
 }
 static int run(string[] args) {
   output=Path.Combine(args[0],"Comparisons");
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
   zonal();if(args.Length<2 || args[1]!="rank")network();
   Marshal.FinalReleaseComObject(workspace);workspace=null;
   ao.Shutdown();return 0;
 }
}