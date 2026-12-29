# ANJUMANG v4.0 — बदलाव

- ANIMADHU SEWA login और API proxy हटाए।
- अपना Admin username/password login जोड़ा।
- Existing encrypted HttpOnly session mechanism रखा।
- FPS_Master से SmartPDS district/AFSO mapping जोड़ी।
- SmartPDS Key Register POST integration जोड़ा।
- Key_Register tab में records upsert किए जाते हैं।
- CSV, Print/PDF और Manual Send history रखी।
- Non-Transaction/Portability को अभी अगला चरण रखा; पुराने ANIMADHU engine पर निर्भर code हटाया।

# v4.1
- Card number masked (सिर्फ़ आखिरी 4 अंक), Sheet में भी।
- जिला → ब्लॉक → पंचायत → दुकान dropdown, AAY/PHH/यूनिट total।
- Sheet fail होने पर भी रिपोर्ट दिखती है; operator नाम ठीक; पुराना code हटाया।
