// Local knowledge base; the AI mode can extend it with context-specific terms.
const KB = [
["KYC|know your customer","identity","Identity verification by a service.","पहचान की जाँच करने की प्रक्रिया।","A service asks you to verify your identity.","कोई सेवा आपकी पहचान की पुष्टि करती है।"],
["e-KYC","identity","Identity verification completed electronically.","ऑनलाइन पहचान की पुष्टि।","Verification through an official digital service.","आधिकारिक ऑनलाइन सेवा से पहचान की जाँच।"],
["auto-debit|auto debit|recurring payment|mandate","payment","Permission for an agreed payment to repeat automatically.","तय भुगतान को अपने आप दोहराने की अनुमति।","A scheduled monthly bill.","हर महीने तय बिल का भुगतान।","Check the amount, frequency and recipient before agreeing.","सहमति से पहले राशि, समय और प्राप्तकर्ता की जाँच करें।"],
["TDS|tax deducted at source","term","Tax taken from a payment before it reaches the recipient.","भुगतान मिलने से पहले काटा गया कर।","Tax deducted from interest or salary.","ब्याज या वेतन से कर कटना।"],
["nominee","term","A person named to receive or handle certain benefits under the applicable rules.","नियमों के अनुसार लाभ पाने या संभालने के लिए नामित व्यक्ति।","A named person on an account record.","खाते में नामित व्यक्ति।"],
["CIBIL|credit score","term","A record or score used to assess credit history.","उधार चुकाने के इतिहास से जुड़ा रिकॉर्ड या अंक।","A lender reviews credit history.","ऋणदाता भुगतान इतिहास देखता है।"],
["cookies|cookie consent","interface","Small records a website stores in the browser to remember settings or activity.","वेबसाइट द्वारा ब्राउज़र में रखे छोटे रिकॉर्ड।","Remembering your language preference.","भाषा की पसंद याद रखना।"],
["2FA|two-factor authentication|multi-factor authentication","security","A second verification step, in addition to your password.","पासवर्ड के अलावा दूसरी पहचान जाँच।","A verification prompt after sign-in.","लॉगिन के बाद दूसरी जाँच।"],
["OTP|one-time password|verification code","security","A short-lived code used to confirm identity or an action.","पहचान या कार्रवाई की पुष्टि करने वाला थोड़ी देर के लिए मान्य कोड।","A code requested by an official service.","आधिकारिक सेवा द्वारा माँगा गया कोड।","Never share verification codes with other people. Never enter one on an unverified page.","अन्य लोगों से कोड साझा न करें। असत्यापित पेज पर कोड न डालें।"],
["session expired","interface","Your previous sign-in session has ended.","आपका पिछला लॉगिन सत्र समाप्त हो गया है।","A site may ask you to sign in again.","साइट फिर से लॉगिन माँग सकती है।"],
["privacy policy","policy","Explains how a service handles information about users.","सेवा उपयोगकर्ताओं की जानकारी कैसे संभालती है, इसका विवरण।","A policy describes data collection.","नीति बताती है कि कौन-सी जानकारी ली जाती है।"],
["terms and conditions|terms of service","policy","Rules that describe how a service may be used.","सेवा के उपयोग से जुड़े नियम।","Rules about cancellations or responsibilities.","रद्द करने या जिम्मेदारियों से जुड़े नियम।"],
["consent|authorize|authorise|permission","interface","Agreement or permission for a particular action.","किसी विशेष कार्रवाई के लिए सहमति या अनुमति।","Allowing a website to use a feature.","वेबसाइट को किसी सुविधा के उपयोग की अनुमति।"],
["mandatory|required field|required","form","Information the form requires before it can be submitted.","फॉर्म भेजने से पहले आवश्यक जानकारी।","A required contact field.","अनिवार्य संपर्क विवरण।"],
["optional","form","You may leave this blank unless other instructions apply.","आप इसे खाली छोड़ सकते हैं, यदि कोई अन्य नियम न हो।","An optional middle-name field.","मध्य नाम का वैकल्पिक स्थान।"],
["submit|submission","interface","Send the entered information to the service.","भरी हुई जानकारी सेवा को भेजना।","Submitting an application.","आवेदन भेजना।"],
["eligibility|eligibility criteria","term","Conditions that must be met to qualify for something.","पात्र होने के लिए आवश्यक शर्तें।","Age or education requirements for a course.","पाठ्यक्रम की आयु या शिक्षा संबंधी शर्तें।"],
["prerequisite","term","Something needed before beginning another activity.","किसी गतिविधि से पहले आवश्यक चीज़।","A course required before advanced study.","आगे की पढ़ाई से पहले आवश्यक पाठ्यक्रम।"],
["enrolment|enrollment|registration","term","Signing up or recording participation.","नाम दर्ज करने या भागीदारी दर्ज करने की प्रक्रिया।","Registering for a class.","कक्षा के लिए पंजीकरण।"],
["acknowledgement|acknowledgment","term","Confirmation that something was received or noted.","कुछ मिलने या दर्ज होने की पुष्टि।","An application receipt.","आवेदन प्राप्ति की पुष्टि।"],
["jurisdiction","term","The area or authority where particular legal rules apply.","वह क्षेत्र या प्राधिकरण जहाँ कानूनी नियम लागू हैं।","An office responsible for a district.","किसी जिले के लिए जिम्मेदार कार्यालय।"],
["grievance|grievance redressal","term","A complaint and the process for addressing it.","शिकायत और उसके समाधान की प्रक्रिया।","A complaint about a service.","किसी सेवा के बारे में शिकायत।"],
["affidavit","term","A written statement formally declared to be true.","सत्य होने की औपचारिक घोषणा वाला लिखित बयान।","A declaration required by an official process.","आधिकारिक प्रक्रिया में आवश्यक घोषणा।"],
["declaration|self declaration","form","A statement confirming that information is accurate to the best of your knowledge.","अपनी जानकारी के अनुसार सही विवरण की पुष्टि।","Confirming application details.","आवेदन विवरण की पुष्टि।"],
["beneficiary","term","A person or group intended to receive a benefit.","लाभ पाने के लिए निर्धारित व्यक्ति या समूह।","A person named for a service benefit.","सेवा लाभ के लिए नामित व्यक्ति।"],
["refund|reimbursement","term","Money returned after an eligible payment or expense.","योग्य भुगतान या खर्च के बाद वापस मिली राशि।","A refund for a cancelled order.","रद्द किए गए ऑर्डर की धनवापसी।"],
["cancellation policy|non-refundable","policy","Rules governing cancellation and whether money is returned.","रद्द करने और धनवापसी के नियम।","Booking terms may limit refunds.","बुकिंग नियम धनवापसी सीमित कर सकते हैं।"],
["subscription|auto-renewal|auto renewal","payment","A service that may continue and charge periodically.","ऐसी सेवा जो नियमित रूप से जारी रह सकती है और शुल्क ले सकती है।","A monthly membership.","मासिक सदस्यता।","Check renewal charges and cancellation conditions.","नवीनीकरण शुल्क और रद्द करने की शर्तें देखें।"],
["shipping|dispatch","term","Sending an ordered item to its destination.","ऑर्डर की गई वस्तु को गंतव्य तक भेजना।","An item shipped to an address.","पते पर भेजा गया सामान।"],
["estimated delivery","term","An approximate date when an item may arrive.","वस्तु पहुँचने की अनुमानित तारीख।","An expected arrival window.","अनुमानित पहुँचने का समय।"],
["deductible|co-payment","term","A portion of a covered cost that may need to be paid separately.","कवर किए गए खर्च का वह भाग जिसे अलग से देना पड़ सकता है।","Part of an eligible claim cost.","योग्य दावे के खर्च का हिस्सा।"],
["premium","term","A periodic payment for an insurance policy, or a higher-priced service depending on context.","संदर्भ के अनुसार बीमा का नियमित शुल्क या अधिक मूल्य वाली सेवा।","An insurance premium.","बीमा का शुल्क।"],
["appointment|consultation","term","A scheduled meeting with a professional or service.","किसी विशेषज्ञ या सेवा के साथ तय समय की बैठक।","A scheduled clinic visit.","क्लिनिक जाने का तय समय।"],
["captcha","interface","A check intended to distinguish people from automated software.","इंसान और स्वचालित सॉफ़्टवेयर में अंतर करने की जाँच।","Selecting pictures in a verification challenge.","सत्यापन में चित्र चुनना।"],
["upload|attachment","interface","Send a file from your device to the website.","अपने उपकरण से वेबसाइट पर फ़ाइल भेजना।","Attaching a document.","दस्तावेज़ जोड़ना।"],
["download","interface","Save a file from a website to your device.","वेबसाइट से अपने उपकरण पर फ़ाइल सहेजना।","Saving a reference document.","संदर्भ दस्तावेज़ सहेजना।"],
["unsubscribe","interface","Stop receiving a subscription or messages, depending on the service.","सेवा के अनुसार सदस्यता या संदेश प्राप्त करना बंद करना।","Removing yourself from a mailing list.","मेल सूची से हटना।"],
["verify|verification","interface","Check that information or identity is accurate.","जानकारी या पहचान सही होने की जाँच।","Confirming an email address.","ईमेल की पुष्टि करना।"],
["date of birth|DOB","form","The date on which a person was born.","किसी व्यक्ति की जन्म तिथि।","A date in the format requested by the form.","फॉर्म में माँगे गए प्रारूप में तारीख।"],
["postal code|PIN code|zip code","form","A code identifying a postal delivery area.","डाक वितरण क्षेत्र की पहचान करने वाला कोड।","A six-digit Indian postal PIN.","भारत का छह अंकों का डाक पिन।"],
["reference number|application ID","form","An identifier used to track a particular application or record.","किसी आवेदन या रिकॉर्ड का पता लगाने के लिए पहचान संख्या।","A number on an application receipt.","आवेदन रसीद पर दी संख्या।"],
["immediate action|act now|urgent action","risk","A phrase asking you to act quickly.","जल्दी कार्रवाई करने के लिए कहा गया वाक्यांश।","A message asking for an immediate response.","तुरंत उत्तर माँगने वाला संदेश।","Urgency can be a pressure tactic. Verify the request independently.","जल्दबाजी दबाव डालने की तरकीब हो सकती है। स्वतंत्र रूप से पुष्टि करें।"],
["share your password|share your OTP|send your OTP|share your PIN","risk","A request for confidential authentication information.","गोपनीय सत्यापन जानकारी माँगने का अनुरोध।","Someone asks for a login secret.","कोई लॉगिन की गोपनीय जानकारी माँगता है।","Do not share passwords, PINs or verification codes.","पासवर्ड, पिन या सत्यापन कोड साझा न करें।"],
["guaranteed return|guaranteed returns|prize claim|claim your reward","risk","A claim promising a certain benefit or reward.","पक्का लाभ या पुरस्कार देने का दावा।","A message promising a reward.","पुरस्कार का वादा करने वाला संदेश।","Unexpected promises may be misleading. Verify independently.","अप्रत्याशित वादे भ्रामक हो सकते हैं। स्वतंत्र पुष्टि करें।"]
];
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
function redact(s){return String(s||"").replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi,"[email removed]").replace(/\b\d{6,}\b/g,"[number removed]").replace(/\b(?:\+?\d[\s-]?){10,}\b/g,"[number removed]").slice(0,16000);}
function detect(text,lang,types){
 const hits=[];
 for(const [aliases,kind,en,hi,exEn,exHi,wEn,wHi] of KB){
 if(types&&!types.includes(kind))continue;
 for(const alias of aliases.split("|")){
 const m=text.match(new RegExp("(^|[^\\p{L}\\p{N}])("+esc(alias)+")(?=$|[^\\p{L}\\p{N}])","iu"));
 if(m){hits.push({term:m[2],kind,explanation:lang==="hi"?hi:en,example:lang==="hi"?exHi:exEn,warning:lang==="hi"?wHi||"":wEn||""});break;}
 }
 }
 return hits;
}
function contextOf(page){
 let t=(page.title+" "+page.text).toLowerCase();
 const domains=[["Education",/student|course|learning|school|syllabus/],["Government / public services",/government|citizen|eligibility|application form|certificate/],["Shopping",/cart|checkout|shipping|product|delivery/],["Financial services",/bank|insurance|credit|kyc|premium/],["Healthcare",/patient|clinic|appointment|hospital/],["Travel",/booking|flight|hotel|itinerary/]];
 return (domains.find(d=>d[1].test(t))||["General website"])[0];
}
function formHints(fields,lang){
 return fields.filter(f=>f.label&&f.label.length<90).slice(0,18).map(f=>{
 const known=detect(f.label,lang);
 const name=f.label;
 const required=f.required;
 const isSecret=/password|otp|pin|card|account|aadhaar|verification code/i.test(name)||f.type==="password";
 const guidance=isSecret?(lang==="hi"?"यह संवेदनशील जानकारी का स्थान हो सकता है। केवल आधिकारिक सेवा पर आवश्यकता समझकर आगे बढ़ें।":"This may ask for sensitive information. Verify the service and understand why it is needed."):
 (known[0]?.explanation||(lang==="hi"?"यह फॉर्म का एक स्थान है। दिए गए लेबल और आधिकारिक निर्देश के अनुसार इसे समझें।":"This is a form field. Use its label and official instructions to understand what is being requested."));
 return {term:name,kind:"form",explanation:guidance+(required?(lang==="hi"?" यह अनिवार्य है।":" This field is required."):""),example:known[0]?.example||"",warning:isSecret?(lang==="hi"?"गोपनीय जानकारी साझा न करें।":"Do not share confidential information with others."):""};
 });
}
function chooseTools(page){return ["detect_jargon","analyse_ui",...(page.fields.length?["analyse_forms"]:[]),"detect_risks"];}
function mergeItems(items){const seen=new Set();return items.filter(x=>{const k=x.term.trim().toLowerCase();if(!k||seen.has(k))return false;seen.add(k);return true;}).sort((a,b)=>Number(Boolean(b.warning))-Number(Boolean(a.warning))).slice(0,45);}
// v1.2: local extractive summary (picks the most representative sentences; does not rewrite or translate).
const STOP=new Set("the and for with this that are was were been have has had but not you your our from they their will can all any may more also into than then there here what when which who how its it's about over such only other these those each".split(" "));
function summarize(text,n=3){
 const clean=String(text||"").replace(/\s+/g," ");
 const sents=(clean.match(/[^.!?।]+[.!?।]+/g)||[]).map(s=>s.trim()).filter(s=>s.length>=35&&s.length<=260&&s.split(" ").length>=6);
 if(!sents.length)return [];
 const words=s=>(s.toLowerCase().match(/[\p{L}]{3,}/gu)||[]).filter(w=>!STOP.has(w));
 const freq={};for(const w of words(clean))freq[w]=(freq[w]||0)+1;
 const scored=sents.map((s,i)=>{const ws=words(s);return {s,i,sc:ws.reduce((a,w)=>a+(freq[w]||0),0)/Math.sqrt(ws.length||1)*(i<6?1.15:1)};}).sort((a,b)=>b.sc-a.sc);
 const seen=new Set(),picked=[];
 for(const x of scored){const k=x.s.toLowerCase().slice(0,40);if(seen.has(k))continue;seen.add(k);picked.push(x);if(picked.length>=n)break;}
 return picked.sort((a,b)=>a.i-b.i).map(x=>x.s);
}
// v1.2: rule-based risk badge. Flags warning signs only; never declares a page safe.
function riskCheck(page,url,lang){
 const hi=lang==="hi",reasons=[];let score=0;
 const add=(w,en,hin)=>{score+=w;reasons.push(hi?hin:en);};
 let u=null;try{u=new URL(url);}catch(e){}
 const text=((page.title||"")+" "+(page.text||"")).toLowerCase();
 const fields=page.fields||[];
 const hasSecret=fields.some(f=>f.type==="password"||/password|otp|\bpin\b|card number|cvv|aadhaar/i.test(f.label||""));
 const pay=/payment|pay now|credit card|debit card|\bupi\b|checkout|cvv/.test(text);
 if(u){
  const host=u.hostname.toLowerCase();
  const local=host==="localhost"||/^127\./.test(host)||host==="[::1]";
  if(u.protocol!=="https:"&&!local){if(hasSecret||pay)add(3,"This page is not using HTTPS but asks for sensitive or payment details.","यह पेज HTTPS का उपयोग नहीं करता, फिर भी संवेदनशील या भुगतान जानकारी माँगता है।");else add(1,"This page is not using HTTPS.","यह पेज HTTPS का उपयोग नहीं करता।");}
  if(/^\d{1,3}(\.\d{1,3}){3}$/.test(host)&&!local)add(2,"The address is a raw IP number, not a website name.","पता वेबसाइट के नाम की जगह सीधा IP नंबर है।");
  if(host.includes("xn--"))add(2,"The address uses look-alike (punycode) characters.","पते में मिलते-जुलते (punycode) अक्षर हैं।");
  if((host.match(/-/g)||[]).length>=3||host.split(".").length>=5)add(1,"The address is unusually long or hyphenated.","पता असामान्य रूप से लंबा या हाइफ़न वाला है।");
  if(/(login|verify|secure|update|kyc|refund|reward|prize)/.test(host)&&host.includes("-"))add(2,"The address mixes a trusted-sounding word with hyphens, a common look-alike pattern.","पते में भरोसेमंद लगने वाला शब्द और हाइफ़न हैं, जो नकली साइटों में आम है।");
  if(/\.(xyz|top|click|icu|zip|work|loan)$/.test(host))add(1,"The address ends in a domain type often misused for scams.","पते का अंत ऐसे डोमेन से है जिसका अक्सर गलत उपयोग होता है।");
 }
 const urgent=/act now|immediately|urgent|within 24 hours|last chance|limited time|account (will be )?(suspended|blocked|closed)/.test(text);
 if(urgent)add(hasSecret?2:1,"The page pressures you to act quickly.","पेज आपको जल्दी कार्रवाई करने के लिए दबाव डालता है।");
 if(/(share|send|enter|tell|provide).{0,25}(otp|\bpin\b|password|cvv)/.test(text))add(2,"The text asks you to share an OTP, PIN or password.","टेक्स्ट में OTP, PIN या पासवर्ड साझा करने को कहा गया है।");
 if(/guaranteed returns?|you have won|claim your (reward|prize)|lottery/.test(text))add(2,"The page promises a guaranteed reward or prize.","पेज पक्के इनाम या लाभ का वादा करता है।");
 const level=score>=4?"red":score>=2?"amber":"green";
 return {level,score,reasons};
}
if(typeof module!=="undefined")module.exports={KB,detect,redact,contextOf,formHints,chooseTools,mergeItems,summarize,riskCheck};
