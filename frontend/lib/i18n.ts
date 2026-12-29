'use client';
import { useSyncExternalStore } from 'react';

export type Language = 'en' | 'hi' | 'mr';
export const LANGUAGES: { code: Language; label: string }[] = [{ code: 'en', label: 'English' }, { code: 'hi', label: 'हिन्दी' }, { code: 'mr', label: 'मराठी' }];
const KEY = 'udyog-language';

// English text -> [Hindi, Marathi]. Anything missing stays in English.
const WORDS: Record<string, [string, string]> = {
  'Financial analysis': ['वित्तीय विश्लेषण', 'आर्थिक विश्लेषण'],
  'Customers & payments': ['ग्राहक और भुगतान', 'ग्राहक आणि देयके'],
  'Transactions': ['लेन-देन', 'व्यवहार'],
  'Invoices': ['बिल', 'बिले'],
  'Reminders': ['रिमाइंडर', 'स्मरणपत्रे'],
  'All workspaces': ['सभी व्यवसाय', 'सर्व व्यवसाय'],
  'Upload your business records': ['अपने व्यवसाय के रिकॉर्ड अपलोड करें', 'तुमच्या व्यवसायाच्या नोंदी अपलोड करा'],
  'Try a sample business': ['नमूना व्यवसाय आज़माएँ', 'नमुना व्यवसाय वापरून पाहा'],
  'Validate and run analysis': ['जाँचें और विश्लेषण करें', 'तपासा आणि विश्लेषण करा'],
  'Business performance': ['व्यवसाय का प्रदर्शन', 'व्यवसायाची कामगिरी'],
  'Total revenue': ['कुल बिक्री', 'एकूण विक्री'],
  'Total expenses': ['कुल खर्च', 'एकूण खर्च'],
  'Estimated profit': ['अनुमानित लाभ', 'अंदाजे नफा'],
  'Period margin': ['लाभ मार्जिन', 'नफ्याचे प्रमाण'],
  'Revenue and expenses': ['बिक्री और खर्च', 'विक्री आणि खर्च'],
  'Forecast': ['पूर्वानुमान', 'अंदाज'],
  'Cash projection': ['नकदी का अनुमान', 'रोख रकमेचा अंदाज'],
  'Evidence and suggested actions': ['प्रमाण और सुझाए गए कदम', 'पुरावे आणि सुचवलेली पावले'],
  'Save this analysis': ['यह विश्लेषण सहेजें', 'हे विश्लेषण जतन करा'],
  'Download PDF report': ['PDF रिपोर्ट डाउनलोड करें', 'PDF अहवाल डाउनलोड करा'],
  'Share on WhatsApp': ['WhatsApp पर भेजें', 'WhatsApp वर पाठवा'],
  'Send by email': ['ईमेल से भेजें', 'ईमेलने पाठवा'],
  'Business health': ['व्यवसाय की सेहत', 'व्यवसायाचे आरोग्य'],
  'Health score': ['सेहत स्कोर', 'आरोग्य गुण'],
  'Strong': ['मज़बूत', 'मजबूत'], 'Steady': ['स्थिर', 'स्थिर'], 'Needs attention': ['ध्यान देने की ज़रूरत', 'लक्ष देण्याची गरज'],
  'Profit margin': ['लाभ मार्जिन', 'नफ्याचे प्रमाण'],
  'Sales growth': ['बिक्री में बढ़त', 'विक्रीतील वाढ'],
  'Loss-making months': ['घाटे वाले महीने', 'तोट्याचे महिने'],
  'Cash reserve': ['नकद भंडार', 'रोख राखीव'],
  'Collections': ['वसूली', 'वसुली'],
  'Borrowing': ['कर्ज़', 'कर्ज'],
  'Loan readiness': ['लोन की तैयारी', 'कर्जाची तयारी'],
  'Ready to apply': ['आवेदन के लिए तैयार', 'अर्जासाठी तयार'], 'Nearly ready': ['लगभग तैयार', 'जवळजवळ तयार'], 'Not ready yet': ['अभी तैयार नहीं', 'अजून तयार नाही'],
  'Repayment cover': ['किस्त चुकाने की क्षमता', 'हप्ता फेडण्याची क्षमता'],
  'Profitable months': ['लाभ वाले महीने', 'नफ्याचे महिने'],
  'Length of records': ['रिकॉर्ड की अवधि', 'नोंदींचा कालावधी'],
  'Cash after repayments': ['किस्त के बाद नकदी', 'हप्त्यानंतरची रोकड'],
  'Good': ['अच्छा', 'चांगले'], 'Watch': ['नज़र रखें', 'लक्ष ठेवा'], 'Problem': ['समस्या', 'अडचण'],
  'Customers and payments': ['ग्राहक और भुगतान', 'ग्राहक आणि देयके'],
  'Sales invoices': ['बिक्री के बिल', 'विक्रीची बिले'],
  'Unpaid invoices': ['बकाया बिल', 'थकीत बिले'],
  'Already overdue': ['देय तिथि निकल चुकी', 'मुदत उलटलेली'],
  'Likely to be late': ['देर होने की संभावना', 'उशीर होण्याची शक्यता'],
  'Late so far': ['अब तक देर से', 'आतापर्यंत उशिरा'],
  'Signals from your data': ['आपके डेटा से संकेत', 'तुमच्या डेटामधील संकेत'],
  'What stands out': ['मुख्य बातें', 'महत्त्वाच्या बाबी'],
  'Who to follow up with': ['किससे संपर्क करें', 'कोणाचा पाठपुरावा करावा'],
  'Profitability': ['लाभप्रदता', 'नफाक्षमता'],
  'By customer': ['ग्राहक के अनुसार', 'ग्राहकानुसार'], 'By product': ['उत्पाद के अनुसार', 'उत्पादनानुसार'],
  'How reliable is this': ['यह कितना भरोसेमंद है', 'हे किती विश्वासार्ह आहे'],
  'Late-payment model': ['देर से भुगतान का मॉडल', 'उशिरा देयकाचे मॉडेल'],
  'Bank entries': ['बैंक प्रविष्टियाँ', 'बँक नोंदी'],
  'Transaction check': ['लेन-देन की जाँच', 'व्यवहार तपासणी'],
  'Entries checked': ['जाँची गई प्रविष्टियाँ', 'तपासलेल्या नोंदी'], 'To review': ['देखने योग्य', 'पाहण्यासारख्या'], 'Possible duplicates': ['संभावित दोहराव', 'संभाव्य दुबार नोंदी'],
  'Review list': ['समीक्षा सूची', 'तपासणी यादी'],
  'Entries worth a look': ['ध्यान देने योग्य प्रविष्टियाँ', 'लक्ष देण्याजोग्या नोंदी'],
  'Save decisions': ['निर्णय सहेजें', 'निर्णय जतन करा'],
  'Paper to data': ['काग़ज़ से डेटा', 'कागदावरून डेटा'],
  'Read an invoice': ['बिल पढ़ें', 'बिल वाचा'],
  'Check before use': ['उपयोग से पहले जाँचें', 'वापरण्यापूर्वी तपासा'],
  'Invoice details': ['बिल का विवरण', 'बिलाचा तपशील'],
  'Download as CSV': ['CSV डाउनलोड करें', 'CSV डाउनलोड करा'],
  'Government schemes': ['सरकारी योजनाएँ', 'सरकारी योजना'],
  'See government schemes': ['सरकारी योजनाएँ देखें', 'सरकारी योजना पाहा'],
  'Support for your business': ['आपके व्यवसाय के लिए सहायता', 'तुमच्या व्यवसायासाठी मदत'],
  'Based on your figures': ['आपके आँकड़ों के आधार पर', 'तुमच्या आकडेवारीवर आधारित'],
  'Schemes to look at': ['देखने योग्य योजनाएँ', 'पाहण्यासारख्या योजना'],
  'May fit': ['उपयुक्त हो सकती है', 'योग्य असू शकते'], 'Check first': ['पहले जाँचें', 'आधी तपासा'], 'Not open now': ['अभी बंद है', 'सध्या बंद आहे'],
  'Tax calendar': ['कर कैलेंडर', 'कर दिनदर्शिका'],
  'GST and tax reminders': ['GST और कर रिमाइंडर', 'GST आणि कर स्मरणपत्रे'],
  'Next 60 days': ['अगले 60 दिन', 'पुढील 60 दिवस'], 'Coming up': ['आने वाली तिथियाँ', 'येणाऱ्या तारखा'],
  'Add to calendar': ['कैलेंडर में जोड़ें', 'दिनदर्शिकेत जोडा'],
};

const listeners = new Set<() => void>();
const read = (): Language => {
  try { const v = localStorage.getItem(KEY); return v === 'hi' || v === 'mr' ? v : 'en'; } catch { return 'en'; }
};
let chosen: Language | undefined;

export function setLanguage(language: Language) {
  chosen = language;
  try { localStorage.setItem(KEY, language); } catch { /* private browsing: keep for this visit only */ }
  listeners.forEach((notify) => notify());
}

export function useLanguage(): Language {
  return useSyncExternalStore((notify) => { listeners.add(notify); return () => listeners.delete(notify); }, () => (chosen ??= read()), () => 'en');
}

export function useT() {
  const language = useLanguage();
  return (text: string) => (language === 'en' ? text : WORDS[text]?.[language === 'hi' ? 0 : 1] ?? text);
}
