"""업종 이름표. 한국과 미국을 같은 기준으로 묶으려고 두 나라 모두 Yahoo Finance 의 업종 분류를 쓴다."""

from __future__ import annotations

OTHER = "기타"
FINANCE = "금융"

# 대분류(한국어): {Yahoo 업종 이름: 화면 이름}
SECTORS: dict[str, dict[str, str]] = {
    "기술": {
        "Semiconductors": "반도체", "Semiconductor Equipment & Materials": "반도체 장비·소재", "Electronic Components": "전자부품",
        "Consumer Electronics": "가전·전자제품", "Computer Hardware": "컴퓨터 하드웨어", "Communication Equipment": "통신장비",
        "Scientific & Technical Instruments": "계측·정밀기기", "Electronics & Computer Distribution": "전자제품 유통",
        "Information Technology Services": "IT 서비스", "Software-Application": "응용 소프트웨어", "Software-Infrastructure": "시스템 소프트웨어·보안", "Solar": "태양광"},
    "통신·미디어": {
        "Advertising Agencies": "광고", "Broadcasting": "방송", "Electronic Gaming & Multimedia": "게임", "Entertainment": "엔터테인먼트",
        "Internet Content & Information": "인터넷 플랫폼", "Publishing": "출판", "Telecom Services": "통신서비스"},
    "헬스케어": {
        "Biotechnology": "바이오", "Diagnostics & Research": "진단·연구", "Drug Manufacturers-General": "대형 제약", "Drug Manufacturers-Specialty & Generic": "전문·복제약",
        "Health Information Services": "의료 정보", "Healthcare Plans": "의료보험", "Medical Care Facilities": "병원·요양", "Medical Devices": "의료기기",
        "Medical Instruments & Supplies": "의료용품", "Medical Distribution": "의약품 유통", "Pharmaceutical Retailers": "약국"},
    FINANCE: {
        "Asset Management": "자산운용", "Banks-Diversified": "대형 은행", "Banks-Regional": "은행", "Capital Markets": "증권·투자은행", "Credit Services": "카드·대출",
        "Financial Conglomerates": "금융지주", "Financial Data & Stock Exchanges": "거래소·금융정보", "Insurance Brokers": "보험중개", "Insurance-Diversified": "종합보험",
        "Insurance-Life": "생명보험", "Insurance-Property & Casualty": "손해보험", "Insurance-Reinsurance": "재보험", "Insurance-Specialty": "특수보험",
        "Mortgage Finance": "주택금융", "Shell Companies": "인수목적·껍데기 회사"},
    "부동산": {
        "Real Estate-Development": "부동산 개발", "Real Estate Services": "부동산 서비스", "Real Estate-Diversified": "종합 부동산", "REIT-Healthcare Facilities": "리츠(의료)",
        "REIT-Hotel & Motel": "리츠(호텔)", "REIT-Industrial": "리츠(물류·산업)", "REIT-Office": "리츠(사무실)", "REIT-Residential": "리츠(주거)", "REIT-Retail": "리츠(상가)",
        "REIT-Mortgage": "리츠(대출)", "REIT-Specialty": "리츠(특수)", "REIT-Diversified": "리츠(종합)"},
    "경기소비재": {
        "Apparel Manufacturing": "의류 제조", "Apparel Retail": "의류 판매", "Auto & Truck Dealerships": "자동차 판매", "Auto Manufacturers": "자동차", "Auto Parts": "자동차 부품",
        "Department Stores": "백화점", "Footwear & Accessories": "신발·잡화", "Furnishings, Fixtures & Appliances": "가구·생활가전", "Gambling": "도박·베팅",
        "Home Improvement Retail": "집수리 용품", "Internet Retail": "온라인 쇼핑", "Leisure": "레저용품", "Lodging": "호텔", "Luxury Goods": "명품",
        "Packaging & Containers": "포장재", "Personal Services": "생활 서비스", "Recreational Vehicles": "레저차량", "Residential Construction": "주택 건설",
        "Resorts & Casinos": "리조트·카지노", "Restaurants": "외식", "Specialty Retail": "전문점", "Textile Manufacturing": "섬유", "Travel Services": "여행"},
    "필수소비재": {
        "Beverages-Brewers": "맥주", "Beverages-Non-Alcoholic": "음료", "Beverages-Wineries & Distilleries": "주류", "Confectioners": "제과", "Discount Stores": "할인점",
        "Education & Training Services": "교육", "Farm Products": "농축산물", "Food Distribution": "식품 유통", "Grocery Stores": "슈퍼마켓",
        "Household & Personal Products": "화장품·생활용품", "Packaged Foods": "가공식품", "Tobacco": "담배"},
    "산업재": {
        "Aerospace & Defense": "항공우주·방위", "Airlines": "항공사", "Airports & Air Services": "공항 서비스", "Building Products & Equipment": "건축자재·설비",
        "Business Equipment & Supplies": "사무용품", "Conglomerates": "복합기업", "Consulting Services": "컨설팅", "Electrical Equipment & Parts": "전기장비·배터리",
        "Engineering & Construction": "건설·엔지니어링", "Farm & Heavy Construction Machinery": "중장비", "Industrial Distribution": "산업재 유통",
        "Infrastructure Operations": "인프라 운영", "Integrated Freight & Logistics": "물류", "Marine Shipping": "해운", "Metal Fabrication": "금속가공",
        "Pollution & Treatment Controls": "환경설비", "Railroads": "철도", "Rental & Leasing Services": "렌털", "Security & Protection Services": "보안 서비스",
        "Specialty Business Services": "기업 서비스", "Specialty Industrial Machinery": "산업기계", "Staffing & Employment Services": "인력 서비스",
        "Tools & Accessories": "공구", "Trucking": "트럭 운송", "Waste Management": "폐기물"},
    "소재": {
        "Specialty Chemicals": "정밀화학", "Gold": "금", "Building Materials": "시멘트·골재", "Copper": "구리", "Steel": "철강", "Agricultural Inputs": "비료·농약",
        "Chemicals": "화학", "Other Industrial Metals & Mining": "기타 산업금속", "Lumber & Wood Production": "목재", "Aluminum": "알루미늄",
        "Other Precious Metals & Mining": "기타 귀금속", "Coking Coal": "제철용 석탄", "Paper & Paper Products": "제지", "Silver": "은"},
    "에너지": {
        "Oil & Gas Drilling": "시추", "Oil & Gas E&P": "석유·가스 개발", "Oil & Gas Equipment & Services": "유전 서비스", "Oil & Gas Integrated": "종합 석유",
        "Oil & Gas Midstream": "가스관·저장", "Oil & Gas Refining & Marketing": "정유", "Thermal Coal": "발전용 석탄", "Uranium": "우라늄"},
    "유틸리티": {
        "Utilities-Diversified": "종합 유틸리티", "Utilities-Independent Power Producers": "민자 발전", "Utilities-Regulated Electric": "전력", "Utilities-Regulated Gas": "도시가스",
        "Utilities-Regulated Water": "수도", "Utilities-Renewable": "신재생 발전"},
}


def plain(name: str) -> str:
    """Yahoo 는 긴 줄표와 짧은 줄표를 섞어 쓴다. 하나로 맞춘다."""
    return name.replace(" - ", "-").replace("—", "-").replace("–", "-").strip()


LOOKUP = {en: (sector, ko) for sector, group in SECTORS.items() for en, ko in group.items()}
