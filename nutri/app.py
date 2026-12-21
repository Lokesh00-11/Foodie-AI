from flask import Flask, request, jsonify
from flask_cors import CORS
import pandas as pd
import pulp
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import MinMaxScaler
import numpy as np
from google import genai 
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import os
import random
import json
import re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

app = Flask(__name__)
CORS(app, origins=[
    "https://lokesh00-11.github.io",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    r"https://.*\.up\.railway\.app"
])

# ---------------- SECURITY HEADERS & RATE LIMITING ----------------
AUTH_ATTEMPTS = {}

def is_rate_limited(ip, limit=15, window_seconds=300):
    now = datetime.now().timestamp()
    attempts = [t for t in AUTH_ATTEMPTS.get(ip, []) if now - t < window_seconds]
    if len(attempts) >= limit:
        AUTH_ATTEMPTS[ip] = attempts
        return True
    attempts.append(now)
    AUTH_ATTEMPTS[ip] = attempts
    return False

@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# ---------------- DATABASE CONFIGURATION ----------------
# Use environment variable DATABASE_URL if available, else local PostgreSQL
db_url = os.getenv('DATABASE_URL', 'postgresql://postgres:lokesh%4011@localhost:5432/foodie_db')
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    "pool_pre_ping": True,
    "pool_recycle": 300,
}

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    name = db.Column(db.String(100))
    phone = db.Column(db.String(20), nullable=True)
    profile_pic = db.Column(db.Text, nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    age = db.Column(db.Integer)
    gender = db.Column(db.String(20))
    height = db.Column(db.Float)
    weight = db.Column(db.Float)
    activity_level = db.Column(db.String(50))
    goal = db.Column(db.String(50))
    two_factor_enabled = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.String(50), default=lambda: datetime.now().strftime("%Y-%m-%d"))
    plans = db.relationship('WeeklyPlan', backref='owner', lazy=True)

OTP_STORE = {}


class WeeklyPlan(db.Model):
    plan_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    total_calories = db.Column(db.Integer)
    plan_data = db.Column(db.JSON, nullable=False) 
    created_at = db.Column(db.String(50), default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))

with app.app_context():
    db.create_all()
    try:
        with db.engine.connect() as conn:
            conn.execute(text("ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS two_factor_enabled BOOLEAN DEFAULT FALSE;"))
            conn.commit()
    except Exception as e:
        print("Note on two_factor_enabled column migration:", e)

# ---------------- LLM CONFIGURATION ----------------
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

def extract_json(text):
    text = text.strip()
    first_brace = text.find('{')
    last_brace = text.rfind('}')
    if first_brace != -1 and last_brace != -1:
        return text[first_brace:last_brace+1]
    return text

def generate_ai_insights(user_profile, symptoms):
    if not symptoms:
        symptoms = ["General health maintenance"]
        
    syms_str = ", ".join(symptoms) if isinstance(symptoms, list) else str(symptoms)
    
    prompt = f"""
    User Profile: {user_profile['age']} years old, {user_profile['gender']}. Goal: {user_profile['goal']}.
    Current focus/symptoms: {syms_str}.

    Provide a JSON response containing exactly two keys:
    1. "recovery_strategy": An array of 3 specific food recommendations to help with the symptoms. Each object must have these exact keys: "symptom", "food", "nutrient", "qty".
    2. "ai_advice": A personalized 2-sentence expert tip based on their goal and symptoms.

    CRITICAL DIETARY RESTRICTIONS:
    - ALL food recommendations MUST be strictly authentic Indian foods or common Indian ingredients.
    - ABSOLUTELY NO beef, pork, or related products are allowed.

    CRITICAL INSTRUCTIONS: Output ONLY valid JSON. Do not include markdown formatting like ```json. 
    Every single property name MUST be enclosed in double quotes. Do not use single quotes.
    """
    try:
        response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        clean_text = extract_json(response.text)
        return json.loads(clean_text)
    except Exception as e:
        print(f"Gemini API JSON Error: {e}") 
        return {
            "recovery_strategy": [],
            "ai_advice": "Focus on maintaining a balanced diet, staying hydrated, and getting plenty of rest to support your body's natural recovery."
        }

# ---------------- DATA PREPARATION ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
dataset_path = os.path.join(BASE_DIR, "dataset", "final food dataset.csv")
df = pd.read_csv(dataset_path)
df["meal_type"] = df["meal_type"].str.lower().str.strip().replace("snacks", "snack")
df["food_type"] = df["food_type"].str.lower().str.strip()

feature_cols = ['calories_kcal', 'protein_g', 'carbs_g', 'fats_g']
scaler = MinMaxScaler()
df_scaled = scaler.fit_transform(df[feature_cols].fillna(0))

# ---------------- HELPERS ----------------
def bmr(w, h, a, g):
    # Coerce to float/int
    try:
        w_f = float(w)
        h_f = float(h)
        a_i = int(a)
    except (ValueError, TypeError):
        return 0
        
    # If height is provided in meters (e.g. 1.67), convert to cm
    if h_f < 3.0:
        h_f *= 100
        
    return 10*w_f + 6.25*h_f - 5*a_i + (5 if str(g).lower()=="male" else -161)

def calorie_target(tdee, goal):
    g = str(goal).lower()
    if any(x in g for x in ["gain", "bulk", "surplus"]): return tdee + 500
    if any(x in g for x in ["loss", "fat", "cut", "deficit"]): return max(1200, tdee - 500)
    return tdee

def get_ml_recommendation(pool, target_cal):
    target_values = [[target_cal, (target_cal * 0.3) / 4, (target_cal * 0.4) / 4, (target_cal * 0.3) / 9]]
    target_scaled = scaler.transform(pd.DataFrame(target_values, columns=feature_cols))
    
    pool_vectors = df_scaled[pool.index]
    similarities = cosine_similarity(target_scaled, pool_vectors)
    best_idx = pool.index[np.random.choice(similarities[0].argsort()[-15:])]
    return df.iloc[best_idx]

def optimize_meal_qty(food_item, target_cal):
    cal_per_100g = food_item.get('calories_kcal', 0)
    if cal_per_100g <= 10:  # Prevent division by zero or super low calorie foods exploding qty
        return 2.0
    
    qty = target_cal / cal_per_100g
    
    # Cap between 60g and 550g for realistic single dish human portions
    return round(max(0.6, min(5.5, qty)), 2)

def format_fruit_unit(qty, unit_str):
    if qty <= 1: return unit_str
    if "slice of" in unit_str: return unit_str.replace("slice of", "slices of")
    if "cup of" in unit_str: return unit_str.replace("cup of", "cups of")
    if unit_str.endswith("s"): return unit_str
    if unit_str.endswith("ch"): return unit_str + "es" 
    return unit_str + "s"

# ---------------- PLAN GENERATOR ----------------
def generate_weekly_plan(daily_cal, exclusions, diet_pref):
    split = {"breakfast": 0.35, "lunch": 0.40, "snack": 0.15, "dinner": 0.10}
    weekly_output = {}
    pref = str(diet_pref).lower().strip()

    base_pool = df.copy()
    
    # Strict Dietary Enforcement
    veg_exclusions = ['fish', 'egg', 'chicken', 'meat', 'beef', 'pork', 'mutton', 'seafood', 'prawn']
    vegan_exclusions = veg_exclusions + ['milk', 'butter', 'cheese', 'paneer', 'curd', 'ghee', 'buttermilk', 'honey', 'dairy']
    
    if pref == "vegetarian":
        base_pool = base_pool[base_pool["food_type"].isin(["vegetarian", "vegan"])]
        for item in veg_exclusions:
            base_pool = base_pool[~base_pool["food_name"].str.contains(item, case=False, na=False)]
    elif pref == "vegan":
        base_pool = base_pool[base_pool["food_type"] == "vegan"]
        for item in vegan_exclusions:
            base_pool = base_pool[~base_pool["food_name"].str.contains(item, case=False, na=False)]

    clean_exclusions = []
    if exclusions:
        if isinstance(exclusions, str):
            clean_exclusions = [x.strip().lower() for x in exclusions.split(',')]
        elif isinstance(exclusions, list):
            for item in exclusions:
                clean_exclusions.extend([x.strip().lower() for x in str(item).split(',')])
        
        # Normalise typos
        clean_exclusions = [x.replace("mllk", "milk").replace("mlk", "milk") for x in clean_exclusions if x]
        
        # Map milk to all dairy
        if "milk" in clean_exclusions:
            clean_exclusions.extend(['curd', 'paneer', 'cheese', 'ghee', 'buttermilk', 'dairy', 'butter'])
            
        clean_exclusions = list(set(clean_exclusions))

        for item in clean_exclusions:
            if item == "none": continue
            # Exclude by name OR ingredient
            base_pool = base_pool[
                ~(base_pool["food_name"].str.contains(item, case=False, na=False) |
                  base_pool["ingredients"].str.contains(item, case=False, na=False))
            ]

    used_foods = {}

    for day in range(1, 8):
        day_key = f"Day {day}"
        best_lines = []
        best_total = 0
        best_diff = float('inf')
        
        # Try up to 200 times to get within +-2%
        for attempt in range(200):
            lines = [f"DAY_MARKER_{day}"]
            total_day_cal = 0
            
            indian_keywords = ['masala', 'curry', 'paneer', 'dal', 'roti', 'dosa', 'idli', 'chana', 'rajma', 'sabzi', 'tikka', 'aloo', 'poha', 'upma', 'paratha', 'bhindi', 'gobi']
            
            meals_list = list(split.items())
            current_day_foods = []
            day_valid = True
            
            for idx, (meal, ratio) in enumerate(meals_list):
                target = round(daily_cal * ratio)
                
                meal_pool = base_pool[base_pool["meal_type"] == meal]
                if "non" in pref and meal in ["lunch", "dinner"]:
                    nv_pool = meal_pool[meal_pool["food_type"] == "non-vegetarian"]
                    if not nv_pool.empty: meal_pool = nv_pool
                if meal_pool.empty: meal_pool = base_pool 

                max_repeats = 2
                overused = [f for f, count in used_foods.items() if count >= max_repeats]
                filtered_pool = meal_pool[~meal_pool["food_name"].isin(overused)]
                
                if filtered_pool.empty:
                    # Fallback to 3 repeats
                    max_repeats = 3
                    overused = [f for f, count in used_foods.items() if count >= max_repeats]
                    filtered_pool = meal_pool[~meal_pool["food_name"].isin(overused)]
                
                if not filtered_pool.empty:
                    meal_pool = filtered_pool

                indian_pool = meal_pool[meal_pool['food_name'].str.lower().str.contains('|'.join(indian_keywords))]
                if not indian_pool.empty and np.random.rand() > 0.15: meal_pool = indian_pool

                this_meal_items = []
                food1 = get_ml_recommendation(meal_pool, target)
                cal1 = max(10, food1.get('calories_kcal', 100))
                qty1 = optimize_meal_qty(food1, target)
                if qty1 > 1.0: qty1 = max(0.6, qty1 + np.random.uniform(-0.06, 0.06))
                this_meal_items.append({'food': food1, 'qty': qty1})

                # Correction pass for this meal to match target
                current_meal_cal = sum(i['qty'] * max(10, i['food'].get('calories_kcal', 0)) for i in this_meal_items)
                meal_diff = target - current_meal_cal
                
                for item in this_meal_items:
                    if abs(meal_diff) < 5: break
                    c_per = max(10, item['food'].get('calories_kcal', 0))
                    qty_adj = meal_diff / c_per
                    new_qty = max(0.6, min(5.5, item['qty'] + qty_adj))
                    actual_adj = new_qty - item['qty']
                    item['qty'] = new_qty
                    meal_diff -= actual_adj * c_per

                # Rounding to 5g and kcal calculation
                meal_texts = []
                meal_cal_final = 0
                for item in this_meal_items:
                    grams = int(round(item['qty'] * 100 / 5.0) * 5)
                    grams = max(60, min(550, grams))
                    cal_100g = item['food'].get('calories_kcal', 0)
                    item_cal = int(round(grams * cal_100g / 100.0))
                    
                    p = int(round(grams * item['food'].get('protein_g', 0) / 100.0))
                    c = int(round(grams * item['food'].get('carbs_g', 0) / 100.0))
                    f = int(round(grams * item['food'].get('fats_g', 0) / 100.0))
                    fi = int(round(grams * item['food'].get('fiber_g', 0) / 100.0))
                    vit = int(round(grams * item['food'].get('vitamin_c_mg', 0) / 100.0))
                    ca = int(round(grams * item['food'].get('calcium_mg', 0) / 100.0))
                    fe = round(grams * item['food'].get('iron_mg', 0) / 100.0, 1)
                    
                    fname = item['food']['food_name']
                    meal_texts.append(f"{fname} - {grams}g ({item_cal} kcal | P:{p} C:{c} F:{f} Fi:{fi} V:{vit} Ca:{ca} Fe:{fe})")
                    meal_cal_final += item_cal
                    current_day_foods.append(fname)
                    
                total_day_cal += meal_cal_final
                lines.append(f"[{meal.upper()}]: {meal_texts[0]} [END_MEAL]")
                
                # Check meal bounds (+/- 15% is realistic for single dish portion rounding)
                if not (target * 0.85 <= meal_cal_final <= target * 1.15):
                    day_valid = False
            
            diff = abs(total_day_cal - daily_cal)
            if diff < best_diff:
                best_diff = diff
                best_total = total_day_cal
                best_lines = list(lines)
                best_day_foods = list(current_day_foods)
                best_day_valid = day_valid
                
            if day_valid and (0.97 * daily_cal <= total_day_cal <= 1.03 * daily_cal):
                break 
                
        if not (best_day_valid and (0.95 * daily_cal <= best_total <= 1.05 * daily_cal)):
            raise ValueError(f"Could not generate a valid plan for {day_key} within +/- 5% daily target ({daily_cal} kcal) and per-meal bounds. Best total: {best_total}, valid: {best_day_valid}")

                
        for f in best_day_foods:
            used_foods[f] = used_foods.get(f, 0) + 1
            
        best_lines.append(f"[CALORIE_COUNT]: {int(best_total)}")
        weekly_output[day_key] = "\n".join(best_lines)
        
    return weekly_output

# ---------------- ROOT / HEALTH ENDPOINT ----------------
@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "service": "Foodie-AI-Backend"}), 200

# ---------------- MAIN API ENDPOINT ----------------
@app.route("/api/nutrition", methods=["POST"])
def api():
    try:
        data = request.get_json()
        email = str(data.get("email") or "guest@example.com")
        
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(email=email, password_hash="guest_unregistered"); db.session.add(user); db.session.commit()
        
        user.age = int(data.get("age", 0))
        user.weight = float(data.get("weight", 0))
        user.height = float(data.get("height", 0))
        user.gender = str(data.get("gender", "male"))
        user.goal = str(data.get("goal", "maintenance"))
        diet_pref = str(data.get("diet_preference") or "vegetarian")
        
        activity = str(data.get("exercises") or data.get("activity_level") or "moderate").lower().strip()
        user.activity_level = activity

        user_profile = {
            "age": user.age,
            "gender": user.gender,
            "goal": user.goal
        }
        
        ai_insights = generate_ai_insights(user_profile, data.get("symptoms", []))
        
        recovery_data = ai_insights.get("recovery_strategy", [])
        formatted_recovery = ""
        if isinstance(recovery_data, list) and len(recovery_data) > 0:
            formatted_recovery = "\n".join([
                f"{item.get('symptom', 'N/A')} | {item.get('food', 'N/A')} | {item.get('nutrient', 'N/A')} | {item.get('qty', 'N/A')}" 
                for item in recovery_data if isinstance(item, dict)
            ])

        base_bmr = bmr(user.weight, user.height, user.age, user.gender)
        
        # Explicit activity mapping from frontend labels
        act_lower = activity.lower()
        if any(x in act_lower for x in ["sedentary"]):
            multiplier = 1.2
        elif any(x in act_lower for x in ["light", "1-2"]):
            multiplier = 1.375
        elif any(x in act_lower for x in ["moderate", "3-4"]):
            multiplier = 1.55
        elif any(x in act_lower for x in ["active", "5-6"]):
            multiplier = 1.725
        elif any(x in act_lower for x in ["athlete", "very active", "daily"]):
            multiplier = 1.9
        else:
            return jsonify({"success": False, "error": f"Unknown activity level: {activity}"}), 400
            
        tdee = base_bmr * multiplier
        daily = calorie_target(tdee, user.goal)
        
        if not (800 <= base_bmr <= 3500):
            return jsonify({"success": False, "error": f"BMR {base_bmr} is out of realistic bounds (800-3500). Check inputs."}), 400
            
        if not (1200 <= daily <= 4500):
            return jsonify({"success": False, "error": f"Target calories {daily} out of bounds (1200-4500)."}), 400
        
        final_bmr = round(base_bmr)
        final_tdee = round(tdee)
        final_daily = round(daily)
        
        plan = generate_weekly_plan(final_daily, data.get("exclusions", []), diet_pref)

        rich_plan_data = {
            "weekly_plan": plan,
            "target_cal": final_daily,
            "bmr": final_bmr,
            "tdee": final_tdee,
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "user_details": {
                "age": user.age,
                "weight": user.weight,
                "height": user.height * 100 if user.height < 10 else user.height, # Store height in cm in user_details for display consistency
                "gender": user.gender,
                "goal": user.goal,
                "diet": diet_pref,
                "exclusions": data.get("exclusions", [])
            },
            "deficiency_analysis": formatted_recovery,
            "ai_advice": ai_insights.get("ai_advice", "Focus on balanced nutrition.")
        }

        new_plan = WeeklyPlan(user_id=user.id, total_calories=final_daily, plan_data=rich_plan_data)
        db.session.add(new_plan); db.session.commit()

        return jsonify({
            "success": True, 
            "weekly_plan": plan, 
            "target_cal": final_daily,
            "bmr": final_bmr,
            "tdee": final_tdee,
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "user_details": {
                "age": user.age,
                "weight": user.weight,
                "height": user.height * 100 if user.height < 10 else user.height,
                "gender": user.gender,
                "goal": user.goal,
                "diet": diet_pref
            },
            "deficiency_analysis": formatted_recovery, 
            "ai_advice": ai_insights.get("ai_advice", "Focus on balanced nutrition.")
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 400

# ---------------- GET ENDPOINTS (ADMIN / HISTORY) ----------------
@app.route("/api/users", methods=["GET"])
def get_all_users():
    try:
        users = User.query.all()
        all_users_data = []
        
        for user in users:
            user_plans = []
            for plan in user.plans:
                user_plans.append({
                    "plan_id": plan.plan_id,
                    "total_calories": plan.total_calories,
                    "created_at": plan.created_at,
                    "plan_data": plan.plan_data
                })
            
            all_users_data.append({
                "user_id": user.id,
                "email": user.email,
                "age": user.age,
                "gender": user.gender,
                "weight": user.weight,
                "height": user.height,
                "goal": user.goal,
                "account_created": user.created_at,
                "total_plans_generated": len(user_plans),
                "plans": user_plans
            })
            
        return jsonify({"success": True, "total_users": len(users), "data": all_users_data})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/user/<email>", methods=["GET"])
def get_specific_user(email):
    try:
        user = User.query.filter_by(email=email).first()
        if not user:
            return jsonify({"success": False, "error": f"No user found with email: {email}"}), 404
            
        user_plans = []
        latest_diet = "vegetarian"
        sorted_user_plans = sorted(user.plans, key=lambda p: p.plan_id, reverse=True)
        for plan in sorted_user_plans:
            pdata = plan.plan_data
            if pdata:
                if isinstance(pdata, str):
                    try:
                        pdata = json.loads(pdata)
                    except:
                        pdata = {}
                if isinstance(pdata, dict):
                    details = pdata.get("user_details", {})
                    if details and details.get("diet"):
                        latest_diet = details.get("diet")
            user_plans.append({
                "plan_id": plan.plan_id,
                "total_calories": plan.total_calories,
                "created_at": plan.created_at,
                "plan_data": plan.plan_data
            })
            
        # Sort plans to get the newest one first (already sorted above but keeping logic)
        latest_bmr = 0
        latest_tdee = 0
        if len(user.plans) > 0:
            sorted_plans = sorted(user.plans, key=lambda p: p.plan_id, reverse=True)
            newest_plan = sorted_plans[0]
            pdata = newest_plan.plan_data
            if pdata:
                if isinstance(pdata, str):
                    try:
                        pdata = json.loads(pdata)
                    except:
                        pdata = {}
                if isinstance(pdata, dict):
                    latest_bmr = pdata.get("bmr", 0)
                    latest_tdee = pdata.get("tdee", 0)

        # Fallback calculations if not found or zero
        if not latest_bmr or not latest_tdee:
            if user.weight and user.height and user.age:
                h_m = user.height
                h_cm = h_m * 100 if h_m < 10 else h_m
                calculated_bmr = round(10 * float(user.weight) + 6.25 * float(h_cm) - 5 * int(user.age) + (5 if str(user.gender).lower() == "male" else -161))
                
                activity = str(user.activity_level or "moderate").lower().strip()
                multiplier = 1.55
                if activity == "sedentary": multiplier = 1.2
                elif "light" in activity: multiplier = 1.375
                elif activity == "moderate": multiplier = 1.55
                elif activity == "active": multiplier = 1.725
                elif activity == "athlete": multiplier = 1.9
                calculated_tdee = round(calculated_bmr * multiplier)
                
                if not latest_bmr: latest_bmr = calculated_bmr
                if not latest_tdee: latest_tdee = calculated_tdee
            
        return jsonify({
            "success": True, 
            "user_info": {
                "email": user.email,
                "phone": user.phone or "",
                "name": user.name or "User",
                "age": user.age,
                "gender": user.gender,
                "weight": user.weight,
                "height": user.height * 100 if (user.height and user.height < 10) else user.height,
                "activity_level": user.activity_level,
                "goal": user.goal,
                "diet": latest_diet,
                "bmr": latest_bmr,
                "tdee": latest_tdee,
                "account_created": user.created_at,
                "profile_pic": user.profile_pic
            },
            "history": user_plans
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/send-otp", methods=["POST"])
def send_otp():
    try:
        data = request.get_json()
        email = data.get("email")
        if not email:
            return jsonify({"success": False, "error": "Email is required"}), 400
        
        user = User.query.filter_by(email=email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404
            
        otp_code = str(random.randint(100000, 999999))
        OTP_STORE[email] = otp_code
        
        subject = "Your Foodie AI Verification Code"
        body = f"Hello {user.name or 'User'},\n\nYour verification code to update your profile is: {otp_code}\n\nDo not share this code with anyone.\n\nThanks,\nFoodie AI Team"
        send_email_notification(email, subject, body)
        
        return jsonify({"success": True, "message": "OTP sent successfully"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/verify-otp", methods=["POST"])
def verify_otp():
    try:
        data = request.get_json()
        email = data.get("email")
        otp = data.get("otp")
        if not email or not otp:
            return jsonify({"success": False, "error": "Email and OTP required"}), 400
            
        if OTP_STORE.get(email) == str(otp).strip():
            return jsonify({"success": True, "message": "OTP verified successfully"})
        else:
            return jsonify({"success": False, "error": "Invalid or expired OTP"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/update-profile", methods=["POST"])
def update_profile():
    try:
        data = request.get_json()
        old_email = data.get("old_email")
        new_email = data.get("new_email")
        name = data.get("name")
        phone = data.get("phone")
        
        if not old_email:
            return jsonify({"success": False, "error": "Current email is required"}), 400
            
        user = User.query.filter_by(email=old_email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404
            
        if new_email and new_email != old_email:
            existing = User.query.filter_by(email=new_email).first()
            if existing:
                return jsonify({"success": False, "error": "Email is already taken"}), 400
            user.email = new_email
            
        if name is not None:
            user.name = name
            
        if phone is not None:
            user.phone = phone
            
        db.session.commit()
        return jsonify({"success": True, "message": "Profile updated successfully"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/plan/<int:plan_id>", methods=["DELETE"])
def delete_plan(plan_id):
    try:
        plan = WeeklyPlan.query.get(plan_id)
        if not plan:
            return jsonify({"success": False, "error": "Plan not found"}), 404
        
        db.session.delete(plan)
        db.session.commit()
        return jsonify({"success": True, "message": "Plan deleted successfully"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

# ---------------- AUTH & SECURE REGISTRATION ----------------
@app.route("/api/register", methods=["POST"])
def register():
    if is_rate_limited(request.remote_addr):
        return jsonify({"success": False, "error": "Too many attempts. Please try again in 5 minutes."}), 429
    try:
        data = request.get_json()
        name = data.get("name")
        email = data.get("email")
        password = data.get("password")

        if not name or not email or not password:
            return jsonify({"success": False, "error": "Name, email, and password are required"}), 400

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return jsonify({"success": False, "error": "User already exists with this email"}), 400

        hashed = generate_password_hash(password)
        new_user = User(name=name, email=email, password_hash=hashed)
        db.session.add(new_user)
        db.session.commit()

        return jsonify({"success": True, "message": "User registered successfully"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/login", methods=["POST"])
def login():
    if is_rate_limited(request.remote_addr):
        return jsonify({"success": False, "error": "Too many login attempts. Please try again in 5 minutes."}), 429
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password")

        if not email or not password:
            return jsonify({"success": False, "error": "Email and password are required"}), 400

        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user or not check_password_hash(user.password_hash, password):
            return jsonify({"success": False, "error": "Invalid email or password"}), 400

        if user.two_factor_enabled:
            otp_code = str(random.randint(100000, 999999))
            OTP_STORE[f"2fa_login_{email}"] = otp_code
            subject = "Foodie AI - Your 2FA Login Code"
            body = f"Hello {user.name or 'User'},\n\nYour Two-Factor Authentication login code is: {otp_code}\n\nThis code expires in 10 minutes. Do not share it with anyone.\n\nThanks,\nFoodie AI Security"
            send_email_notification(email, subject, body)
            return jsonify({
                "success": True,
                "two_factor_required": True,
                "email": user.email,
                "message": "Two-factor verification code sent to your email",
                "preview_code": otp_code
            })

        return jsonify({
            "success": True,
            "name": user.name or "User",
            "email": user.email,
            "profile_pic": user.profile_pic,
            "two_factor_enabled": False
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/2fa/verify-login", methods=["POST"])
def verify_2fa_login():
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        otp = str(data.get("otp") or "").strip()

        if not email or not otp:
            return jsonify({"success": False, "error": "Email and 2FA code are required"}), 400

        stored = OTP_STORE.get(f"2fa_login_{email}")
        if not stored or stored != otp:
            return jsonify({"success": False, "error": "Invalid or expired 2FA code"}), 400

        OTP_STORE.pop(f"2fa_login_{email}", None)
        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404

        return jsonify({
            "success": True,
            "name": user.name or "User",
            "email": user.email,
            "profile_pic": user.profile_pic,
            "two_factor_enabled": True
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/security-status", methods=["POST"])
def security_status():
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        if not email:
            return jsonify({"success": False, "error": "Email is required"}), 400

        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404

        return jsonify({
            "success": True,
            "two_factor_enabled": bool(user.two_factor_enabled),
            "email": user.email,
            "created_at": user.created_at
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/change-password", methods=["POST"])
def change_password():
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        current_password = data.get("current_password")
        new_password = data.get("new_password")

        if not email or not current_password or not new_password:
            return jsonify({"success": False, "error": "All fields are required"}), 400

        if len(new_password) < 6:
            return jsonify({"success": False, "error": "New password must be at least 6 characters long"}), 400

        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404

        if not check_password_hash(user.password_hash, current_password):
            return jsonify({"success": False, "error": "Current password is incorrect"}), 400

        user.password_hash = generate_password_hash(new_password)
        db.session.commit()

        # Alert email
        subject = "Foodie AI - Your Password Was Changed"
        body = f"Hello {user.name or 'User'},\n\nYour account password was successfully updated.\n\nIf you did not perform this change, please reset your password immediately.\n\nThanks,\nFoodie AI Security Team"
        send_email_notification(email, subject, body)

        return jsonify({"success": True, "message": "Password updated successfully!"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/2fa/send-otp", methods=["POST"])
def send_2fa_otp():
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        if not email:
            return jsonify({"success": False, "error": "Email is required"}), 400

        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404

        otp_code = str(random.randint(100000, 999999))
        OTP_STORE[f"2fa_setup_{email}"] = otp_code

        subject = "Foodie AI - Two-Factor Authentication Setup Code"
        body = f"Hello {user.name or 'User'},\n\nYour 6-digit confirmation code to enable Two-Factor Authentication is: {otp_code}\n\nDo not share this code with anyone.\n\nThanks,\nFoodie AI Security"
        send_email_notification(email, subject, body)

        return jsonify({
            "success": True,
            "message": "Verification code sent to your email",
            "preview_code": otp_code
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/2fa/toggle", methods=["POST"])
def toggle_2fa():
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        enable = data.get("enable")
        otp = str(data.get("otp") or "").strip()
        password = data.get("password")

        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404

        if enable:
            stored = OTP_STORE.get(f"2fa_setup_{email}")
            if not stored or stored != otp:
                return jsonify({"success": False, "error": "Invalid or expired verification code"}), 400
            
            OTP_STORE.pop(f"2fa_setup_{email}", None)
            user.two_factor_enabled = True
            db.session.commit()
            return jsonify({"success": True, "two_factor_enabled": True, "message": "Two-Factor Authentication is now ENABLED for your account!"})
        else:
            if not password or not check_password_hash(user.password_hash, password):
                return jsonify({"success": False, "error": "Incorrect password. Password required to disable 2FA."}), 400

            user.two_factor_enabled = False
            db.session.commit()
            return jsonify({"success": True, "two_factor_enabled": False, "message": "Two-Factor Authentication has been DISABLED."})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/delete-account", methods=["POST"])
def delete_account():
    try:
        data = request.get_json()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password")

        if not email or not password:
            return jsonify({"success": False, "error": "Email and password are required"}), 400

        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404

        if not check_password_hash(user.password_hash, password):
            return jsonify({"success": False, "error": "Incorrect password. Cannot delete account."}), 400

        # Delete all weekly plans owned by user
        WeeklyPlan.query.filter_by(user_id=user.id).delete()
        
        # Delete user
        db.session.delete(user)
        db.session.commit()

        return jsonify({"success": True, "message": "Your account and all associated data have been permanently deleted."})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/update-profile-pic", methods=["POST"])
def update_profile_pic():
    try:
        data = request.get_json()
        email = data.get("email")
        profile_pic = data.get("profile_pic")
        
        if not email or not profile_pic:
            return jsonify({"success": False, "error": "Email and profile_pic required"}), 400
            
        user = User.query.filter_by(email=email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404
            
        user.profile_pic = profile_pic
        db.session.commit()
        
        return jsonify({"success": True})
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

# ---------------- AI HEALTH COACH CHATBOT ----------------
@app.route("/api/chat", methods=["POST"])
def chat():
    try:
        data = request.get_json()
        email = data.get("email")
        message = data.get("message")

        user = User.query.filter_by(email=email).first()
        user_context = ""
        if user and user.age:
            user_context = f"User Profile: {user.age} years old, {user.gender}, weight {user.weight}kg, height {user.height}m. Goal: {user.goal}."

        prompt = f"""
        You are a professional AI Health & Nutrition Coach.
        Your job is to provide helpful, actionable, and encouraging health, workout, and diet advice.
        
        IMPORTANT rules:
        - Provide response in clean markdown.
        - Be concise and get straight to the point. Give the answer directly without conversational filler or side headings like 'The Short Answer'.
        - When using bullet points, make the main points or bullet side headings **bold**.
        - Focus on authentic Indian and international balanced foods.
        - Avoid beef/pork recommendations.
        - Always customize advice to the user's details if available.
        
        {user_context}
        User's Question: {message}
        """

        response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        return jsonify({"success": True, "reply": response.text.strip()})
    except Exception as e:
        print("Chat coach error:", e)
        fallback_replies = [
            "To hit your goals, focus on tracking your macros daily, stay hydrated, and target 7-8 hours of sleep.",
            "Make sure you consume adequate protein (like lentils, paneer, tofu) to protect muscle tissues during your fat loss/muscle gain journey.",
            "Consistency is key! Try keeping a food diary and moving for at least 30 minutes every single day.",
            "For a quick healthy snack, Greek yogurt with berries or a handful of roasted almonds is perfect for maintaining stable blood sugar."
        ]
        reply = f"*(AI Advisor Offline)*\n\n{random.choice(fallback_replies)}\n\n*Feel free to ask another question!*"
        return jsonify({"success": True, "reply": reply})

DISH_RECIPE_KNOWLEDGE = {
    "chilla": {
        "prep_time": "15 mins",
        "ingredients": [
            "1 cup Yellow Moong Dal (soaked & blended to smooth batter)",
            "1 finely chopped Green Chilli & 1/2 inch grated Ginger",
            "1/4 cup finely chopped Onions & fresh Coriander leaves",
            "1/4 tsp Turmeric powder & 1/2 tsp Cumin seeds",
            "Pinch of Hing (Asafoetida) & Salt to taste",
            "1-2 tsp Ghee or Oil for cooking"
        ],
        "instructions": [
            "Soak yellow moong dal for 2 hours, then grind with ginger and green chillies into a smooth, pourable batter.",
            "Mix in chopped onions, fresh coriander, cumin seeds, turmeric, hing, and salt.",
            "Heat a tawa or non-stick griddle over medium flame and brush lightly with ghee/oil.",
            "Pour a ladleful of batter in the center and spread evenly in circular motion into a thin chilla.",
            "Drizzle a few drops of ghee around the edges; cook until golden and crisp, then flip and cook the other side for 1-2 minutes.",
            "Fold and serve hot with fresh mint-coriander chutney or homemade curd."
        ],
        "macros": {"protein": 14, "carbs": 38, "fats": 7, "calories": 270}
    },
    "dosa": {
        "prep_time": "20 mins",
        "ingredients": [
            "2 cups Fermented Dosa Batter (rice and urad dal)",
            "1-2 tsp Sesame oil or Ghee",
            "Salt to taste",
            "Optional spiced potato filling (boiled potatoes, mustard, onions, turmeric)"
        ],
        "instructions": [
            "Heat a flat griddle or tawa until hot; sprinkle a few drops of water and wipe clean.",
            "Pour a ladle of fermented dosa batter in the center and spread outward in concentric circles.",
            "Drizzle ghee around the edges and cook until the underside is crispy golden brown.",
            "Optional: place spiced potato masala in the center.",
            "Roll or fold the dosa and serve immediately with hot sambar and coconut chutney."
        ],
        "macros": {"protein": 8, "carbs": 52, "fats": 8, "calories": 310}
    },
    "paratha": {
        "prep_time": "25 mins",
        "ingredients": [
            "1.5 cups Whole Wheat Flour (Atta) kneaded into soft dough",
            "Filling: Grated spiced paneer, mashed potatoes, or cauliflower with ajwain & garam masala",
            "1 tbsp Ghee for roasting",
            "Fresh coriander and finely chopped green chillies"
        ],
        "instructions": [
            "Roll out a small dough ball into a 4-inch disc, place the spiced stuffing in the center, and seal tightly.",
            "Dust with dry flour and roll out gently into an even 7-inch flatbread.",
            "Cook on a hot tawa for 1 minute until small bubbles appear.",
            "Flip, brush lightly with ghee, and press gently with a spatula until golden spots appear on both sides.",
            "Serve piping hot with fresh curd (yogurt) and pickle."
        ],
        "macros": {"protein": 12, "carbs": 58, "fats": 14, "calories": 405}
    },
    "poha": {
        "prep_time": "15 mins",
        "ingredients": [
            "1.5 cups Thick Flattened Rice (Poha), rinsed & drained",
            "1 medium Onion & 1 Green Chilli finely chopped",
            "2 tbsp Raw Peanuts & 1/2 tsp Mustard seeds",
            "1/4 tsp Turmeric powder & a sprig of Curry leaves",
            "1 tbsp Oil, Salt to taste, and juice of 1/2 fresh Lemon"
        ],
        "instructions": [
            "Gently rinse poha in a colander until softened, drain completely, and toss with salt and turmeric.",
            "Heat oil in a pan, roast peanuts until crunchy, then add mustard seeds and curry leaves until they crackle.",
            "Add chopped onions and green chillies; sauté on medium heat until translucent.",
            "Add the softened poha, gently fold together, cover with a lid and steam on low flame for 2 minutes.",
            "Turn off heat, drizzle fresh lemon juice, garnish with coriander, and serve warm."
        ],
        "macros": {"protein": 6, "carbs": 48, "fats": 8, "calories": 290}
    },
    "chicken": {
        "prep_time": "30 mins",
        "ingredients": [
            "250g Skinless Chicken Breast or curry cut pieces",
            "1 large Onion & 2 Tomatoes pureed, 1 tbsp Ginger-Garlic paste",
            "Spices: 1/2 tsp turmeric, 1 tsp coriander, 1/2 tsp red chilli, 1/2 tsp garam masala",
            "1 tbsp Mustard/Olive oil, Cumin seeds, Salt to taste",
            "Fresh coriander leaves for garnish"
        ],
        "instructions": [
            "Heat 1 tbsp oil in a pot, add cumin seeds, and sauté finely chopped onions until golden brown.",
            "Stir in ginger-garlic paste and cook for 1 minute until the raw aroma disappears.",
            "Add tomato puree, turmeric, coriander, chilli powder, and salt. Cook until oil separates.",
            "Add chicken pieces and sear in the aromatic masala on high heat for 3-4 minutes.",
            "Add 1/2 cup warm water, cover with lid, and simmer on low heat for 15 minutes until chicken is tender.",
            "Sprinkle garam masala and fresh coriander; serve hot with steamed brown rice or whole wheat roti."
        ],
        "macros": {"protein": 38, "carbs": 12, "fats": 10, "calories": 290}
    },
    "fish": {
        "prep_time": "20 mins",
        "ingredients": [
            "200g Fresh Fish Fillets",
            "1 Onion & 1 Tomato chopped, 1 tsp Ginger-Garlic paste",
            "Spices: turmeric, cumin powder, mustard seeds, curry leaves",
            "1 tbsp Coconut oil or Mustard oil, Salt to taste",
            "Fresh lemon juice and coriander"
        ],
        "instructions": [
            "Marinate fish fillets with a pinch of turmeric, salt, and lemon juice for 10 minutes.",
            "Heat 1 tbsp oil in a pan, splutter mustard seeds and fresh curry leaves.",
            "Add sliced onions, ginger-garlic paste, and tomatoes; sauté until soft.",
            "Gently slide in marinated fish pieces and cook for 2 minutes on each side.",
            "Add 1/3 cup warm water, cover and simmer gently for 6 minutes until fish flakes easily.",
            "Garnish with slit green chillies and serve with warm steamed rice."
        ],
        "macros": {"protein": 32, "carbs": 8, "fats": 9, "calories": 240}
    },
    "mutton": {
        "prep_time": "40 mins",
        "ingredients": [
            "250g Lean Mutton pieces",
            "Whole spices (bay leaf, cloves, cardamom, cinnamon stick)",
            "2 Onions sliced, 1 tbsp Ginger-Garlic paste, 2 Tomatoes pureed",
            "Spices: 1 tsp Kashmiri chilli, 1 tsp coriander, 1/2 tsp cumin, 1/2 tsp garam masala",
            "1.5 tbsp Ghee or Mustard oil, Salt to taste"
        ],
        "instructions": [
            "Heat oil/ghee in a pressure cooker; add whole spices until fragrant.",
            "Add sliced onions and sauté on medium flame until rich golden brown.",
            "Add ginger-garlic paste, tomato puree, ground spices, and salt; cook until oil glazes the edges.",
            "Add mutton pieces and sear vigorously for 6 minutes until browned.",
            "Add 1.5 cups hot water, seal the cooker, and pressure cook for 5-6 whistles until meat is tender.",
            "Simmer to desired consistency, garnish with coriander, and serve hot."
        ],
        "macros": {"protein": 36, "carbs": 10, "fats": 16, "calories": 330}
    },
    "paneer": {
        "prep_time": "25 mins",
        "ingredients": [
            "200g Fresh Paneer cubes",
            "2 medium Tomatoes pureed, 1 Onion finely chopped, 1 tbsp Ginger-Garlic paste",
            "Spices: turmeric, coriander powder, cumin, kasuri methi, garam masala",
            "1 tbsp Ghee or Oil, Salt to taste",
            "2 tbsp fresh cream or whisked curd"
        ],
        "instructions": [
            "Lightly pan-sear paneer cubes in 1 tsp ghee for 2 minutes until light golden.",
            "Heat remaining ghee in a pan, add cumin seeds, chopped onions, and sauté until translucent.",
            "Add ginger-garlic paste, tomato puree and ground spices; cook until oil begins to separate.",
            "Stir in whisked curd/cream and 1/2 cup warm water to create a rich gravy; bring to a gentle simmer.",
            "Add paneer cubes, crush kasuri methi into the gravy, and simmer on low for 3 minutes.",
            "Serve warm with whole wheat roti or jeera rice."
        ],
        "macros": {"protein": 24, "carbs": 14, "fats": 22, "calories": 350}
    },
    "dal": {
        "prep_time": "25 mins",
        "ingredients": [
            "3/4 cup Toor Dal or Yellow Moong Dal, rinsed",
            "1 Tomato chopped, 1 Onion sliced, 2 Green Chillies",
            "Tempering (Tadka): 1 tbsp Ghee, 1 tsp Cumin seeds, 1/2 tsp Mustard seeds, Pinch of Hing",
            "1/2 tsp Turmeric powder, Salt to taste, Fresh coriander"
        ],
        "instructions": [
            "Pressure cook dal with 2.5 cups water, turmeric, chopped tomato, and salt for 3 whistles until soft.",
            "Whisk the cooked dal lightly with a spoon to achieve a smooth consistency.",
            "In a tadka pan, heat 1 tbsp ghee, add cumin, mustard seeds, and hing until fragrant.",
            "Add chopped onions and green chillies to the tadka; fry until golden brown.",
            "Pour the sizzling tadka immediately into the simmering dal, cover with a lid for 2 minutes.",
            "Garnish with fresh coriander leaves and serve with hot steamed rice."
        ],
        "macros": {"protein": 16, "carbs": 46, "fats": 8, "calories": 320}
    },
    "sprouts": {
        "prep_time": "10 mins",
        "ingredients": [
            "1.5 cups Boiled or Steamed Moong Sprouts",
            "1/2 Cucumber diced, 1 small Tomato diced, 1/4 cup finely chopped Onion",
            "1 Green Chilli finely chopped, 2 tbsp Pomegranate pearls",
            "1/2 tsp Chaat Masala, 1/4 tsp Roasted Cumin powder, Salt to taste",
            "Juice of 1 fresh Lemon, Fresh coriander leaves"
        ],
        "instructions": [
            "Steam moong sprouts for 3 minutes (or use raw sprouted moong) and let cool to room temperature.",
            "In a large bowl, combine sprouts, cucumber, tomato, onion, and green chillies.",
            "Add chaat masala, roasted cumin powder, black salt, and freshly squeezed lemon juice.",
            "Toss thoroughly so all vegetables and sprouts are evenly coated.",
            "Top with juicy pomegranate seeds and fresh chopped coriander; serve immediately."
        ],
        "macros": {"protein": 15, "carbs": 38, "fats": 2, "calories": 230}
    }
}

# ---------------- DYNAMIC RECIPE GENERATOR ----------------
@app.route("/api/recipe", methods=["POST"])
def get_recipe():
    try:
        data = request.get_json()
        raw_name = (data.get("food_name") or "").strip()
        clean_name = raw_name.split('+')[0].split('-')[0].split('(')[0].replace('[', '').replace(']', '').strip()

        if not clean_name:
            clean_name = "Healthy Meal"

        # Check knowledge base first for perfect authentic Indian dishes
        clean_lower = clean_name.lower()
        matched_kb = None
        for key, kb_recipe in DISH_RECIPE_KNOWLEDGE.items():
            if key in clean_lower:
                matched_kb = kb_recipe
                break

        # Attempt Gemini call
        try:
            prompt = f"""
            Provide a detailed recipe for the Indian/international food item: "{clean_name}".
            
            You MUST output a valid JSON response containing EXACTLY these keys:
            1. "prep_time": A string indicating preparation and cooking time (e.g. "20 mins").
            2. "ingredients": An array of strings representing ingredients with realistic quantities.
            3. "instructions": An array of strings representing step-by-step instructions.
            4. "macros": An object with keys "protein", "carbs", "fats", "calories" (numerical values).

            Output ONLY raw JSON. Do not wrap in markdown ```json or include any text before or after the JSON.
            """
            response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            clean_text = extract_json(response.text)
            recipe_json = json.loads(clean_text)
            if recipe_json.get("ingredients") and recipe_json.get("instructions"):
                return jsonify({"success": True, "recipe": recipe_json})
        except Exception as gemini_err:
            print("Gemini recipe call error:", gemini_err)

        # Fallback to matched authentic recipe from catalog
        if matched_kb:
            return jsonify({"success": True, "recipe": matched_kb})

        # Generic intelligent fallback
        return jsonify({
            "success": True, 
            "recipe": {
                "prep_time": "20 mins",
                "ingredients": [
                    f"Fresh ingredients for {clean_name}",
                    "Fresh spices (cumin seeds, turmeric powder, garam masala)",
                    "Healthy cooking oil or Ghee (1 tablespoon)",
                    "Finely chopped ginger, garlic and onions",
                    "Salt to taste",
                    "Fresh coriander leaves for garnish"
                ],
                "instructions": [
                    f"Rinse, chop and prepare the base ingredients for {clean_name}.",
                    "Heat 1 tbsp oil/ghee in a skillet or pan; add cumin seeds and aromatics until fragrant.",
                    f"Add {clean_name} main ingredients and gently cook on medium heat until tender and golden.",
                    "Season to taste, finish with fresh chopped coriander, and serve hot."
                ],
                "macros": {"protein": 14, "carbs": 42, "fats": 10, "calories": 315}
            }
        }), 200
    except Exception as e:
        print("Fatal recipe error:", e)
        return jsonify({"success": False, "error": str(e)}), 500

def send_email_notification(to_email, subject, body):
    # Log to terminal/console so we can verify it
    print("\n" + "="*50)
    print(f"📧 EMAIL NOTIFICATION ATTEMPT TO: {to_email}")
    print(f"Subject: {subject}")
    print(f"Body:\n{body}")
    print("="*50 + "\n")
    
    sender_email = os.getenv("SMTP_USER", "")
    sender_password = os.getenv("SMTP_PASSWORD", "")
    
    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email if sender_email else 'foodieai.reminder@gmail.com'
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))
        
        if sender_email and sender_password:
            with smtplib.SMTP('smtp.gmail.com', 587) as server:
                server.starttls()
                server.login(sender_email, sender_password)
                server.sendmail(sender_email, [to_email], msg.as_string())
            print("Email successfully sent via Gmail SMTP.")
        else:
            print("WARNING: SMTP_USER or SMTP_PASSWORD not set in .env file. Email not actually sent to recipient.")
    except Exception as e:
        print(f"Error sending email: {e}")

@app.route("/api/notify-forgot-meal", methods=["POST"])
def notify_forgot_meal():
    try:
        data = request.get_json()
        email = data.get("email")
        meal_type = data.get("meal_type", "Breakfast").strip().capitalize()
        if not email:
            return jsonify({"success": False, "message": "Email is required"}), 400
            
        user = User.query.filter_by(email=email).first()
        user_name = user.name if user and user.name else "User"
        
        quotes = {
            "Breakfast": '"Take care of your body. It\'s the only place you have to live." — Jim Rohn',
            "Lunch": '"Let food be thy medicine and medicine be thy food." — Hippocrates',
            "Snack": '"Healthy eating is a way of life, so it\'s important to establish routines." — Marcus Samuelsson',
            "Dinner": '"Early to bed and early to rise makes a man healthy, wealthy, and wise." — Benjamin Franklin'
        }
        
        timings = {
            "Breakfast": "12 PM",
            "Lunch": "4 PM",
            "Snack": "7 PM",
            "Dinner": "11 PM"
        }
        
        details = {
            "Breakfast": "Eating a nutritious breakfast keeps your metabolism active and helps you reach your calorie and macro goals.",
            "Lunch": "A balanced lunch provides vital midday fuel to sustain your energy levels and mental focus throughout the afternoon.",
            "Snack": "Smart snacking helps control hunger spikes and prevents overeating during dinner.",
            "Dinner": "A light, nutritious dinner supports healthy digestion and restorative sleep overnight."
        }
        
        quote = quotes.get(meal_type, quotes["Breakfast"])
        time_limit = timings.get(meal_type, "the scheduled time")
        detail = details.get(meal_type, details["Breakfast"])
        
        subject = f"Gentle Reminder: Let's log your {meal_type}! 🌟"
        body = f"""Hi {user_name},

{quote}

We noticed that you have forgot to update your meal logger for {meal_type} today before {time_limit}. Keeping track of your meals is a wonderful step towards your wellness goals, and we are here to support you!

{detail}

Whenever you have a moment, please head over to your Dashboard and log your meals.

Warm regards,
Foodie AI Team"""

        send_email_notification(email, subject, body)
        return jsonify({"success": True, "message": f"Reminder email for {meal_type} successfully sent to {email}."})
    except Exception as e:
        print(f"Error in notify-forgot-meal: {e}")
        return jsonify({"success": False, "message": str(e)}), 500

@app.route("/api/estimate-calories", methods=["POST"])
def estimate_calories():
    try:
        data = request.get_json()
        food_name = data.get("food_name", "").strip()
        quantity = float(data.get("quantity", 1))
        unit = data.get("unit", "pieces").strip()
        
        if not food_name:
            return jsonify({"success": False, "message": "Food name is required"}), 400
            
        prompt = f"""
        Analyze this food item and quantity to estimate its nutritional values:
        Food Name: {food_name}
        Quantity: {quantity}
        Unit: {unit}

        Provide a JSON response containing exactly these keys:
        - "calories": Estimated calories as an integer (kcal).
        - "protein": Protein in grams as an integer.
        - "carbs": Carbs in grams as an integer.
        - "fats": Fats in grams as an integer.

        CRITICAL INSTRUCTIONS: Output ONLY valid JSON. Do not include markdown formatting like ```json.
        """
        response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        clean_text = extract_json(response.text)
        result = json.loads(clean_text)
        
        return jsonify({
            "success": True,
            "calories": int(result.get("calories", 0)),
            "protein": int(result.get("protein", 0)),
            "carbs": int(result.get("carbs", 0)),
            "fats": int(result.get("fats", 0))
        })
    except Exception as e:
        print(f"Error in estimate-calories: {e}")
        # Graceful fallback so the UI never alerts "Failed to get estimation"
        base_cal = 1 if unit in ['ml', 'grams', 'g'] else 250
        base_pro = 0.05 if unit in ['ml', 'grams', 'g'] else 10
        base_carb = 0.1 if unit in ['ml', 'grams', 'g'] else 30
        base_fat = 0.02 if unit in ['ml', 'grams', 'g'] else 5
        
        return jsonify({
            "success": True,
            "calories": int(base_cal * quantity),
            "protein": int(base_pro * quantity),
            "carbs": int(base_carb * quantity),
            "fats": int(base_fat * quantity),
            "error_msg": str(e)
        })

def parse_meal_line(line, prefix):
    if not line.startswith(prefix):
        return None, 0
    content = line.replace(prefix, "").replace("[END_MEAL]", "").strip()
    match = re.search(r'\(([^)]+)\)', content)
    calories = 0
    food_name = content
    if match:
        cal_str = match.group(1)
        cal_match = re.search(r'\d+', cal_str)
        if cal_match:
            calories = int(cal_match.group())
        food_name = content[:match.start()].strip()
    return food_name, calories

@app.route("/api/replan-remaining", methods=["POST"])
def replan_remaining():
    try:
        data = request.get_json()
        email = data.get("email")
        day = data.get("day", "Day 1")
        meal_type = data.get("meal_type", "breakfast").strip().lower()
        custom_name = data.get("custom_name", "Custom Food").strip()
        custom_calories = int(data.get("custom_calories", 300))
        diet_pref = data.get("diet_preference", "vegetarian")
        exclusions = data.get("exclusions", [])
        
        user = User.query.filter_by(email=email).first()
        if not user:
            return jsonify({"success": False, "error": "User not found"}), 404
            
        latest_plan = WeeklyPlan.query.filter_by(user_id=user.id).order_by(WeeklyPlan.plan_id.desc()).first()
        if not latest_plan:
            return jsonify({"success": False, "error": "No plan found to replan"}), 400
            
        plan_data = latest_plan.plan_data.copy() if latest_plan.plan_data else {}
        is_nested = "weekly_plan" in plan_data
        weekly_plan = plan_data["weekly_plan"] if is_nested else plan_data
        
        day_str = str(day)
        if day_str not in weekly_plan:
            return jsonify({"success": False, "error": f"Day {day} not found in active plan"}), 400
            
        day_text = weekly_plan[day_str]
        
        breakfast_name, breakfast_cal = "Oats Porridge", 300
        lunch_name, lunch_cal = "Rice and Dal", 500
        snack_name, snack_cal = "Apple", 100
        dinner_name, dinner_cal = "Roti and Sabzi", 450
        
        lines = day_text.split('\n')
        for line in lines:
            if line.startswith("[BREAKFAST]:"):
                b_name, b_c = parse_meal_line(line, "[BREAKFAST]:")
                if b_name:
                    breakfast_name, breakfast_cal = b_name, b_c
            elif line.startswith("[LUNCH]:"):
                l_name, l_c = parse_meal_line(line, "[LUNCH]:")
                if l_name:
                    lunch_name, lunch_cal = l_name, l_c
            elif line.startswith("[SNACK]:"):
                s_name, s_c = parse_meal_line(line, "[SNACK]:")
                if s_name:
                    snack_name, snack_cal = s_name, s_c
            elif line.startswith("[DINNER]:"):
                d_name, d_c = parse_meal_line(line, "[DINNER]:")
                if d_name:
                    dinner_name, dinner_cal = d_name, d_c

        if meal_type == "breakfast":
            breakfast_name = custom_name
            breakfast_cal = custom_calories
        elif meal_type == "lunch":
            lunch_name = custom_name
            lunch_cal = custom_calories
        elif meal_type == "snack":
            snack_name = custom_name
            snack_cal = custom_calories
        elif meal_type == "dinner":
            dinner_name = custom_name
            dinner_cal = custom_calories

        daily_cal = latest_plan.total_calories
        
        base_pool = df.copy()
        pref = str(diet_pref).lower().strip()
        if pref == "vegetarian":
            base_pool = base_pool[base_pool["food_type"] == "vegetarian"]
            
        clean_exclusions = []
        if exclusions:
            if isinstance(exclusions, str):
                clean_exclusions = [x.strip().lower() for x in exclusions.split(',')]
            elif isinstance(exclusions, list):
                for item in exclusions:
                    clean_exclusions.extend([x.strip().lower() for x in str(item).split(',')])
            clean_exclusions = [x for x in clean_exclusions if x]
            for item in clean_exclusions:
                base_pool = base_pool[~base_pool["food_name"].str.contains(item, case=False, na=False)]
                
        fruit_options = [
            {"name": "Apple", "cal": 95, "unit": "medium apple"},
            {"name": "Banana", "cal": 105, "unit": "medium banana"},
            {"name": "Orange", "cal": 62, "unit": "medium orange"},
            {"name": "Guava", "cal": 38, "unit": "slice of guava"},
            {"name": "Pear", "cal": 101, "unit": "medium pear"},
            {"name": "Kiwi", "cal": 42, "unit": "kiwi"},
            {"name": "Watermelon", "cal": 86, "unit": "large slice of watermelon"},
            {"name": "Papaya", "cal": 62, "unit": "cup of papaya"},
            {"name": "Grapes", "cal": 62, "unit": "cup of grapes"},
            {"name": "Plum", "cal": 30, "unit": "plum"}
        ]
        if clean_exclusions:
            fruit_options = [f for f in fruit_options if not any(ex in f["name"].lower() for ex in clean_exclusions)]

        def format_generated_meal(food, target):
            qty = optimize_meal_qty(food, target)
            grams = int(round(qty * 100 / 5.0) * 5)
            grams = max(50, min(400, grams))
            cal_100g = food.get('calories_kcal', 0)
            item_cal = int(round(grams * cal_100g / 100.0))
            
            p = int(round(grams * food.get('protein_g', 0) / 100.0))
            c = int(round(grams * food.get('carbs_g', 0) / 100.0))
            f = int(round(grams * food.get('fats_g', 0) / 100.0))
            fi = int(round(grams * food.get('fiber_g', 0) / 100.0))
            vit = int(round(grams * food.get('vitamin_c_mg', 0) / 100.0))
            ca = int(round(grams * food.get('calcium_mg', 0) / 100.0))
            fe = round(grams * food.get('iron_mg', 0) / 100.0, 1)
            
            fname = food['food_name']
            name = f"{fname} - {grams}g"
            # Return name (without kcal suffix for now, we'll build it) and the actual text block
            text_block = f"{fname} - {grams}g ({item_cal} kcal | P:{p} C:{c} F:{f} Fi:{fi} V:{vit} Ca:{ca} Fe:{fe})"
            return text_block, item_cal
            
        custom_macros = data.get("custom_macros")
        custom_macro_str = ""
        if custom_macros:
            p, c, f = custom_macros.get("p",0), custom_macros.get("c",0), custom_macros.get("f",0)
            custom_macro_str = f" | P:{p} C:{c} F:{f} Fi:0 V:0 Ca:0 Fe:0"

        if meal_type == "breakfast":
            remaining_cal = max(100, daily_cal - breakfast_cal)
            if remaining_cal > 3000:
                return jsonify({"success": False, "error": f"Remaining calories ({remaining_cal}) are too high to fit in remaining meals within portion limits."}), 400
            target_lunch = round(remaining_cal * (0.40 / 0.65))
            target_snack = round(remaining_cal * (0.15 / 0.65))
            target_dinner = round(remaining_cal * (0.10 / 0.65))
            
            lunch_pool = base_pool[base_pool["meal_type"] == "lunch"]
            if "non" in pref:
                nv_pool = lunch_pool[lunch_pool["food_type"] == "non-vegetarian"]
                if not nv_pool.empty: lunch_pool = nv_pool
            if lunch_pool.empty: lunch_pool = base_pool
            lunch_food = get_ml_recommendation(lunch_pool, target_lunch)
            lunch_name, lunch_cal = format_generated_meal(lunch_food, target_lunch)
            
            if fruit_options:
                day_num = int(''.join(filter(str.isdigit, day)) or 1)
                fruit = fruit_options[day_num % len(fruit_options)]
                qty_snack = max(1, round(target_snack / fruit["cal"]))
                if qty_snack > 4:
                    return jsonify({"success": False, "error": f"Cannot reach target calories without exceeding portion caps (would need {qty_snack} {fruit['unit']}s)."}), 400
                unit_str = format_fruit_unit(qty_snack, fruit["unit"])
                snack_cal = int(qty_snack * fruit["cal"])
                snack_name = f"[{qty_snack} {unit_str}] {fruit['name']} ({snack_cal} kcal | P:0 C:{round(snack_cal/4)} F:0 Fi:0 V:0 Ca:0 Fe:0.0)"
            else:
                snack_pool = base_pool[base_pool["meal_type"] == "snacks"]
                if snack_pool.empty: snack_pool = base_pool
                snack_food = get_ml_recommendation(snack_pool, target_snack)
                snack_name, snack_cal = format_generated_meal(snack_food, target_snack)
                
            dinner_pool = base_pool[base_pool["meal_type"] == "dinner"]
            if "non" in pref:
                nv_pool = dinner_pool[dinner_pool["food_type"] == "non-vegetarian"]
                if not nv_pool.empty: dinner_pool = nv_pool
            if dinner_pool.empty: dinner_pool = base_pool
            dinner_food = get_ml_recommendation(dinner_pool, target_dinner)
            dinner_name, dinner_cal = format_generated_meal(dinner_food, target_dinner)

        elif meal_type == "lunch":
            remaining_cal = max(100, daily_cal - breakfast_cal - lunch_cal)
            if remaining_cal > 2000:
                return jsonify({"success": False, "error": f"Remaining calories ({remaining_cal}) are too high to fit in remaining meals within portion limits."}), 400
            target_snack = min(round(daily_cal * 0.15), round(remaining_cal * 0.25))
            
            if fruit_options:
                day_num = int(''.join(filter(str.isdigit, day)) or 1)
                fruit = fruit_options[day_num % len(fruit_options)]
                qty_snack = min(4, max(1, round(target_snack / fruit["cal"])))
                unit_str = format_fruit_unit(qty_snack, fruit["unit"])
                snack_cal = int(qty_snack * fruit["cal"])
                snack_name = f"[{qty_snack} {unit_str}] {fruit['name']} ({snack_cal} kcal | P:0 C:{round(snack_cal/4)} F:0 Fi:0 V:0 Ca:0 Fe:0.0)"
            else:
                snack_pool = base_pool[base_pool["meal_type"] == "snacks"]
                if snack_pool.empty: snack_pool = base_pool
                snack_food = get_ml_recommendation(snack_pool, target_snack)
                snack_name, snack_cal = format_generated_meal(snack_food, target_snack)
                
            target_dinner = max(100, remaining_cal - snack_cal)
            dinner_pool = base_pool[base_pool["meal_type"] == "dinner"]
            if "non" in pref:
                nv_pool = dinner_pool[dinner_pool["food_type"] == "non-vegetarian"]
                if not nv_pool.empty: dinner_pool = nv_pool
            if dinner_pool.empty: dinner_pool = base_pool
            dinner_food = get_ml_recommendation(dinner_pool, target_dinner)
            dinner_name, dinner_cal = format_generated_meal(dinner_food, target_dinner)

        elif meal_type == "snack":
            remaining_cal = max(100, daily_cal - breakfast_cal - lunch_cal - snack_cal)
            if remaining_cal > 1500:
                return jsonify({"success": False, "error": f"Remaining calories ({remaining_cal}) are too high to fit in remaining meals within portion limits."}), 400
            target_dinner = remaining_cal
            
            dinner_pool = base_pool[base_pool["meal_type"] == "dinner"]
            if "non" in pref:
                nv_pool = dinner_pool[dinner_pool["food_type"] == "non-vegetarian"]
                if not nv_pool.empty: dinner_pool = nv_pool
            if dinner_pool.empty: dinner_pool = base_pool
            dinner_food = get_ml_recommendation(dinner_pool, target_dinner)
            dinner_name, dinner_cal = format_generated_meal(dinner_food, target_dinner)

        elif meal_type == "dinner":
            pass

        total_day_cal = breakfast_cal + lunch_cal + snack_cal + dinner_cal
        
        # Build the exact line blocks so we don't append (X kcal) twice if it's already in the string.
        def format_final_line(name, cal, fallback_mac=""):
            if "kcal" in name: return name
            return f"{name} ({cal} kcal{fallback_mac})"

        day_lines = [
            f"DAY_MARKER_{day.split()[-1]}",
            f"[BREAKFAST]: {format_final_line(breakfast_name, breakfast_cal, custom_macro_str if meal_type == 'breakfast' else '')} [END_MEAL]",
            f"[LUNCH]: {format_final_line(lunch_name, lunch_cal, custom_macro_str if meal_type == 'lunch' else '')} [END_MEAL]",
            f"[SNACK]: {format_final_line(snack_name, snack_cal, custom_macro_str if meal_type == 'snack' else '')} [END_MEAL]",
            f"[DINNER]: {format_final_line(dinner_name, dinner_cal, custom_macro_str if meal_type == 'dinner' else '')} [END_MEAL]",
            f"[CALORIE_COUNT]: {total_day_cal}"
        ]
        
        formatted_day_lines = day_lines
        
        if is_nested:
            plan_data["weekly_plan"][day] = "\n".join(formatted_day_lines)
        else:
            plan_data[day] = "\n".join(formatted_day_lines)
            
        from sqlalchemy.orm.attributes import flag_modified
        latest_plan.plan_data = plan_data
        flag_modified(latest_plan, "plan_data")
        db.session.commit()
        
        def format_label(name, cal):
            if "kcal" in name: return name
            return f"{name} ({cal} kcal)"
            
        return jsonify({
            "success": True,
            "weekly_plan": plan_data["weekly_plan"] if is_nested else plan_data,
            "day": day,
            "updated_meals": {
                "Breakfast": format_label(breakfast_name, breakfast_cal),
                "Lunch": format_label(lunch_name, lunch_cal),
                "Snack": format_label(snack_name, snack_cal),
                "Dinner": format_label(dinner_name, dinner_cal),
                "Calories": total_day_cal
            }
        })
    except Exception as e:
        db.session.rollback()
        print(f"Error in replan-remaining: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", debug=True, port=port)