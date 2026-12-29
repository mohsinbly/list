import {google} from 'googleapis';
let cached;
function client(){if(cached)return cached;const email=process.env.GOOGLE_SERVICE_ACCOUNT_EMAIL,key=(process.env.GOOGLE_PRIVATE_KEY||'').replace(/\\n/g,'\n');if(!email||!key||!process.env.SPREADSHEET_ID)throw new Error('Google Sheets credentials configure नहीं हैं।');const auth=new google.auth.JWT({email,key,scopes:['https://www.googleapis.com/auth/spreadsheets']});cached=google.sheets({version:'v4',auth});return cached;}
async function ensureSheet(name){const api=client(),id=process.env.SPREADSHEET_ID;const meta=await api.spreadsheets.get({spreadsheetId:id,fields:'sheets.properties.title'});const found=(meta.data.sheets||[]).some(s=>s.properties.title===name);if(!found)await api.spreadsheets.batchUpdate({spreadsheetId:id,requestBody:{requests:[{addSheet:{properties:{title:name}}}]}});return api;}
export async function appendManualLog(row){const api=await ensureSheet('Manual_Service_Log'),id=process.env.SPREADSHEET_ID;const meta=await api.spreadsheets.values.get({spreadsheetId:id,range:'Manual_Service_Log!A1:H1'}).catch(()=>({data:{values:[]}}));if(!meta.data.values?.length)await api.spreadsheets.values.update({spreadsheetId:id,range:'Manual_Service_Log!A1:H1',valueInputOption:'RAW',requestBody:{values:[['Timestamp','Operator_FPS_ID','FPS_ID','Month','Year','Action','Record_Count','Note']]}});await api.spreadsheets.values.append({spreadsheetId:id,range:'Manual_Service_Log!A:H',valueInputOption:'USER_ENTERED',insertDataOption:'INSERT_ROWS',requestBody:{values:[[new Date().toISOString(),row.operator||'',row.fpsId||'',String(row.month||''),String(row.year||''),row.action||'',Number(row.recordCount||0),String(row.note||'').slice(0,250)]]}});return true;}
export async function readFpsMaster(){const api=client(),id=process.env.SPREADSHEET_ID;const r=await api.spreadsheets.values.get({spreadsheetId:id,range:'FPS_Master!A:Z'});const vals=r.data.values||[];if(vals.length<2)return [];const hs=vals[0].map(x=>String(x).trim().toLowerCase());const find=(...names)=>names.map(n=>hs.indexOf(n.toLowerCase())).find(i=>i>=0);const ix={id:find('fps_id','fps id','shop_id','shop id'),name:find('fps_name','name','dealer_name','dealer name'),district:find('district'),block:find('block'),gp:find('gp','gram_panchayat','gram panchayat'),status:find('status','is_active'),distCode:find('dist_code','district_code'),afsoCode:find('afso_code')};if(ix.id==null)throw new Error('FPS_Master में FPS_ID header नहीं मिला।');return vals.slice(1).filter(r=>r[ix.id]).map(r=>({fpsId:String(r[ix.id]).trim(),name:ix.name==null?'':r[ix.name]||'',district:ix.district==null?'':r[ix.district]||'',block:ix.block==null?'':r[ix.block]||'',gp:ix.gp==null?'':r[ix.gp]||'',status:ix.status==null?'':r[ix.status]||'',distCode:ix.distCode==null?'':String(r[ix.distCode]||'').trim(),afsoCode:ix.afsoCode==null?'':String(r[ix.afsoCode]||'').trim()}));}


export async function saveKeyRegister({fpsId,month,year,heading,records}){
 const api=await ensureSheet('Key_Register'),id=process.env.SPREADSHEET_ID;
 const headers=['FPS_ID','Month','Year','RC_ID','Units','Family_Head','Scheme','Wheat','FRice','Sugar','Source','Updated_At','Row_Key'];
 const meta=await api.spreadsheets.values.get({spreadsheetId:id,range:'Key_Register!A1:M1'}).catch(()=>({data:{values:[]}}));
 if((meta.data.values?.[0]?.length||0)<13)await api.spreadsheets.values.update({spreadsheetId:id,range:'Key_Register!A1:M1',valueInputOption:'RAW',requestBody:{values:[headers]}});
 const existing=await api.spreadsheets.values.get({spreadsheetId:id,range:'Key_Register!A2:M'}).catch(()=>({data:{values:[]}}));
 const rows=records.map(r=>[String(fpsId),String(month),String(year),String(r.rc_id??''),String(r.units??''),String(r.family_head??''),String(r.scheme_name_en??''),String(r['Wheat-12']??''),String(r['FRice-12']??''),String(r['Sugar-12']??''),'SMARTPDS_KEY_REGISTER',new Date().toISOString(),r.row_key]);
 const keyOf=r=>[r[0],r[1],r[2],r[12]].join('|'),lookup=new Map();
 (existing.data.values||[]).forEach((r,i)=>lookup.set(keyOf(r),i+2));
 const updates=[],appends=[];
 for(const row of rows){const n=lookup.get(keyOf(row));if(n)updates.push({range:`Key_Register!A${n}:M${n}`,values:[row]});else appends.push(row);}
 if(updates.length)await api.spreadsheets.values.batchUpdate({spreadsheetId:id,requestBody:{valueInputOption:'RAW',data:updates}});
 if(appends.length)await api.spreadsheets.values.append({spreadsheetId:id,range:'Key_Register!A:M',valueInputOption:'RAW',insertDataOption:'INSERT_ROWS',requestBody:{values:appends}});
 return rows.length;
}
