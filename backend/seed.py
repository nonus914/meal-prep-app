"""Seed script creating backend/mealprep.db with ~220 Ciqual ingredients, French supermarkets, and TheMealDB photos."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import quote

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "mealprep.db"

STORES: List[Tuple[str, float]] = [
    ("Lidl", 0.85),
    ("Aldi", 0.87),
    ("Leclerc", 0.93),
    ("Intermarché", 0.98),
    ("Auchan", 1.02),
    ("Carrefour", 1.05),
]

# Tuple format:
# (name, english_name, kcal, protein, carbs, fat, aisle, is_halal, is_vegetarien, is_sans_poisson, is_sans_porc, avg_price_per_kg)
IngredientTuple = Tuple[str, str, float, float, float, float, str, int, int, int, int, float]

INGREDIENTS: List[IngredientTuple] = [
    # --- Fruits & Légumes (58) ---
    ("Oignon jaune", "Onion", 40, 1.1, 9.3, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 1.60),
    ("Oignon rouge", "Red Onion", 42, 1.1, 9.3, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.20),
    ("Ail", "Garlic", 149, 6.4, 33.1, 0.5, "Fruits & Légumes", 1, 1, 1, 1, 6.50),
    ("Échalote", "Shallots", 72, 2.5, 16.8, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 4.90),
    ("Carotte", "Carrots", 41, 0.9, 9.6, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 1.50),
    ("Tomate", "Tomatoes", 18, 0.9, 3.9, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.80),
    ("Tomate cerise", "Cherry Tomatoes", 24, 1.1, 4.6, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 5.20),
    ("Courgette", "Zucchini", 17, 1.2, 3.1, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.30),
    ("Aubergine", "Aubergine", 25, 1.0, 5.9, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.90),
    ("Poivron rouge", "Red Pepper", 31, 1.0, 6.0, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 3.50),
    ("Poivron vert", "Green Pepper", 20, 0.9, 4.6, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 3.10),
    ("Poivron jaune", "Yellow Pepper", 27, 1.0, 6.3, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 3.60),
    ("Brocoli", "Broccoli", 34, 2.8, 6.6, 0.4, "Fruits & Légumes", 1, 1, 1, 1, 3.20),
    ("Chou-fleur", "Cauliflower", 25, 1.9, 5.0, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.60),
    ("Chou kale", "Kale", 49, 4.3, 8.8, 0.9, "Fruits & Légumes", 1, 1, 1, 1, 5.90),
    ("Chou rouge", "Red Cabbage", 31, 1.4, 7.4, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.10),
    ("Chou blanc", "Cabbage", 25, 1.3, 5.8, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 1.80),
    ("Épinards frais", "Spinach", 23, 2.9, 3.6, 0.4, "Fruits & Légumes", 1, 1, 1, 1, 4.80),
    ("Roquette", "Rocket", 25, 2.6, 3.7, 0.7, "Fruits & Légumes", 1, 1, 1, 1, 9.50),
    ("Champignons de Paris", "Mushrooms", 22, 3.1, 3.3, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 4.50),
    ("Champignons shiitake", "Shiitake Mushrooms", 34, 2.2, 6.8, 0.5, "Fruits & Légumes", 1, 1, 1, 1, 14.90),
    ("Poireau", "Leek", 31, 1.5, 6.2, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.40),
    ("Concombre", "Cucumber", 15, 0.7, 3.6, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.20),
    ("Laitue romaine", "Romaine Lettuce", 17, 1.2, 3.3, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 3.40),
    ("Haricots verts frais", "Green Beans", 31, 1.8, 7.0, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 4.60),
    ("Asperges vertes", "Asparagus", 20, 2.2, 3.9, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 8.90),
    ("Radis roses", "Radishes", 16, 0.7, 3.4, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 3.20),
    ("Betterave cuite", "Beetroot", 43, 1.6, 9.6, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.80),
    ("Fenouil", "Fennel", 31, 1.2, 7.3, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 3.40),
    ("Navet", "Turnips", 28, 0.9, 6.4, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.10),
    ("Pomme de terre", "Potatoes", 77, 2.0, 17.5, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 1.45),
    ("Patate douce", "Sweet Potato", 86, 1.6, 20.1, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.70),
    ("Avocat", "Avocado", 160, 2.0, 8.5, 14.7, "Fruits & Légumes", 1, 1, 1, 1, 6.20),
    ("Citron jaune", "Lemon", 29, 1.1, 9.3, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 3.00),
    ("Citron vert", "Lime", 30, 0.7, 10.5, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 4.50),
    ("Banane", "Banana", 89, 1.1, 22.8, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 1.90),
    ("Pomme", "Apple", 52, 0.3, 13.8, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.40),
    ("Poire", "Pear", 57, 0.4, 15.2, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.80),
    ("Orange", "Orange", 47, 0.9, 11.8, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.30),
    ("Kiwi", "Kiwi", 61, 1.1, 14.7, 0.5, "Fruits & Légumes", 1, 1, 1, 1, 4.20),
    ("Mangue fraîche", "Mango", 60, 0.8, 15.0, 0.4, "Fruits & Légumes", 1, 1, 1, 1, 5.50),
    ("Ananas frais", "Pineapple", 50, 0.5, 13.1, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 3.40),
    ("Fraises", "Strawberries", 32, 0.7, 7.7, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 6.90),
    ("Myrtilles", "Blueberries", 57, 0.7, 14.5, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 12.50),
    ("Framboises", "Raspberries", 52, 1.2, 11.9, 0.7, "Fruits & Légumes", 1, 1, 1, 1, 13.90),
    ("Raisin blanc", "Grapes", 69, 0.7, 18.1, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 3.90),
    ("Gingembre frais", "Ginger", 80, 1.8, 17.8, 0.8, "Fruits & Légumes", 1, 1, 1, 1, 8.50),
    ("Persil frais", "Parsley", 36, 3.0, 6.3, 0.8, "Fruits & Légumes", 1, 1, 1, 1, 14.00),
    ("Coriandre fraîche", "Coriander", 23, 2.1, 3.7, 0.5, "Fruits & Légumes", 1, 1, 1, 1, 15.00),
    ("Basilic frais", "Basil", 23, 3.2, 2.7, 0.6, "Fruits & Légumes", 1, 1, 1, 1, 16.00),
    ("Ciboulette fraîche", "Chives", 30, 3.3, 4.4, 0.7, "Fruits & Légumes", 1, 1, 1, 1, 15.00),
    ("Menthe fraîche", "Mint", 44, 3.3, 8.4, 0.7, "Fruits & Légumes", 1, 1, 1, 1, 15.00),
    ("Céleri branche", "Celery", 16, 0.7, 3.0, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.60),
    ("Courge butternut", "Butternut Squash", 45, 1.0, 11.7, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.20),
    ("Potimarron", "Pumpkin", 34, 1.2, 7.5, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.50),
    ("Céleri-rave", "Celeriac", 42, 1.5, 9.2, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.30),
    ("Piment rouge", "Red Chilli", 40, 1.9, 8.8, 0.4, "Fruits & Légumes", 1, 1, 1, 1, 9.90),
    ("Oignon nouveau", "Spring Onions", 32, 1.8, 7.3, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 4.50),

    # --- Boucherie/Poissonnerie (38) ---
    ("Blanc de poulet", "Chicken Breast", 121, 23.0, 0.0, 2.6, "Boucherie/Poissonnerie", 1, 0, 1, 1, 10.90),
    ("Cuisse de poulet", "Chicken Thighs", 172, 19.5, 0.0, 10.2, "Boucherie/Poissonnerie", 1, 0, 1, 1, 6.90),
    ("Aiguillettes de poulet", "Chicken Tenders", 118, 23.2, 0.0, 2.2, "Boucherie/Poissonnerie", 1, 0, 1, 1, 11.90),
    ("Pilons de poulet", "Chicken Legs", 165, 19.0, 0.0, 9.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 6.20),
    ("Escalope de dinde", "Turkey Breast", 111, 24.0, 0.0, 1.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 11.50),
    ("Dinde hachée 5% MG", "Turkey Mince", 125, 22.0, 0.0, 4.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 12.20),
    ("Steak haché boeuf 5% MG", "Lean Minced Beef", 137, 21.0, 0.0, 5.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 14.50),
    ("Steak haché boeuf 15% MG", "Minced Beef", 215, 19.0, 0.0, 15.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 11.90),
    ("Boeuf à braiser (bourguignon)", "Beef Shin", 148, 21.5, 0.0, 6.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 13.80),
    ("Émincé de boeuf", "Beef Strips", 142, 22.0, 0.0, 5.8, "Boucherie/Poissonnerie", 1, 0, 1, 1, 15.90),
    ("Bavette de boeuf", "Beef Skirt", 145, 21.8, 0.0, 6.2, "Boucherie/Poissonnerie", 1, 0, 1, 1, 18.50),
    ("Gigot d'agneau", "Lamb Leg", 198, 20.0, 0.0, 13.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 17.50),
    ("Côtelettes d'agneau", "Lamb Chops", 230, 18.5, 0.0, 17.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 19.90),
    ("Épaule d'agneau", "Lamb Shoulder", 215, 19.0, 0.0, 15.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 15.90),
    ("Escalope de veau", "Veal", 126, 21.5, 0.0, 4.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 21.00),
    ("Blanquette de veau", "Veal", 145, 20.5, 0.0, 6.8, "Boucherie/Poissonnerie", 1, 0, 1, 1, 16.50),
    ("Magret de canard", "Duck Breast", 201, 18.5, 0.0, 14.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 18.90),
    ("Filet mignon de porc", "Pork Tenderloin", 143, 21.5, 0.0, 6.0, "Boucherie/Poissonnerie", 0, 0, 1, 0, 11.90),
    ("Côte de porc", "Pork Chops", 210, 19.5, 0.0, 14.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 8.90),
    ("Échine de porc", "Pork", 232, 18.0, 0.0, 17.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 7.90),
    ("Porc haché", "Minced Pork", 240, 17.5, 0.0, 18.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 8.50),
    ("Saucisse de Toulouse", "Sausages", 295, 14.5, 1.5, 25.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 9.80),
    ("Chipolatas de porc", "Sausages", 285, 14.8, 1.2, 24.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 9.50),
    ("Merguez boeuf/agneau", "Sausages", 265, 15.5, 2.0, 21.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 10.90),
    ("Pavé de saumon", "Salmon", 208, 20.0, 0.0, 13.4, "Boucherie/Poissonnerie", 1, 0, 0, 1, 22.90),
    ("Saumon fumé", "Smoked Salmon", 185, 21.0, 0.0, 11.0, "Boucherie/Poissonnerie", 1, 0, 0, 1, 29.00),
    ("Filet de cabillaud", "Cod", 82, 18.0, 0.0, 0.7, "Boucherie/Poissonnerie", 1, 0, 0, 1, 17.90),
    ("Filet de colin d'Alaska", "Haddock", 78, 17.5, 0.0, 0.6, "Boucherie/Poissonnerie", 1, 0, 0, 1, 12.50),
    ("Filet de dorade", "Sea Bream", 115, 19.5, 0.0, 3.8, "Boucherie/Poissonnerie", 1, 0, 0, 1, 18.90),
    ("Filet de bar", "Sea Bass", 124, 20.0, 0.0, 4.5, "Boucherie/Poissonnerie", 1, 0, 0, 1, 21.50),
    ("Filet de maquereau", "Mackerel", 205, 19.0, 0.0, 13.9, "Boucherie/Poissonnerie", 1, 0, 0, 1, 11.90),
    ("Filet de truite", "Trout", 148, 20.5, 0.0, 7.2, "Boucherie/Poissonnerie", 1, 0, 0, 1, 16.90),
    ("Dos de lieu noir", "Pollock", 81, 18.2, 0.0, 0.8, "Boucherie/Poissonnerie", 1, 0, 0, 1, 13.90),
    ("Crevettes décortiquées cuites", "Prawns", 99, 21.0, 0.9, 1.1, "Boucherie/Poissonnerie", 1, 0, 0, 1, 18.50),
    ("Gambas crues", "King Prawns", 90, 20.5, 0.5, 0.8, "Boucherie/Poissonnerie", 1, 0, 0, 1, 21.90),
    ("Moules fraîches", "Mussels", 86, 12.0, 3.7, 2.2, "Boucherie/Poissonnerie", 1, 0, 0, 1, 5.90),
    ("Anneaux de calamar", "Squid", 92, 16.0, 3.0, 1.4, "Boucherie/Poissonnerie", 1, 0, 0, 1, 14.50),
    ("Noix de Saint-Jacques", "Scallops", 88, 17.5, 2.5, 0.8, "Boucherie/Poissonnerie", 1, 0, 0, 1, 32.00),

    # --- Frais (38) ---
    ("Oeufs frais", "Eggs", 143, 12.6, 0.7, 9.5, "Frais", 1, 1, 1, 1, 4.50),
    ("Blanc d'oeuf liquide", "Egg White", 52, 11.0, 0.7, 0.2, "Frais", 1, 1, 1, 1, 5.90),
    ("Lait demi-écrémé", "Milk", 46, 3.2, 4.8, 1.6, "Frais", 1, 1, 1, 1, 1.10),
    ("Boisson soja nature", "Soy Milk", 38, 3.3, 1.8, 1.9, "Frais", 1, 1, 1, 1, 1.80),
    ("Boisson amande sans sucre", "Almond Milk", 15, 0.5, 0.3, 1.2, "Frais", 1, 1, 1, 1, 2.10),
    ("Yaourt nature 0%", "Yogurt", 42, 4.5, 5.2, 0.2, "Frais", 1, 1, 1, 1, 2.40),
    ("Yaourt grec nature", "Greek Yogurt", 97, 9.0, 3.8, 5.0, "Frais", 1, 1, 1, 1, 4.20),
    ("Fromage blanc 0%", "Fromage Frais", 48, 8.0, 3.8, 0.2, "Frais", 1, 1, 1, 1, 2.60),
    ("Skyr nature", "Skyr", 62, 10.0, 4.0, 0.2, "Frais", 1, 1, 1, 1, 4.90),
    ("Crème fraîche liquide 30%", "Double Cream", 292, 2.2, 2.8, 30.0, "Frais", 1, 1, 1, 1, 4.80),
    ("Crème fraîche légère 15%", "Single Cream", 162, 2.6, 3.8, 15.0, "Frais", 1, 1, 1, 1, 4.20),
    ("Crème de soja cuisine", "Soy Cream", 170, 2.0, 2.5, 16.5, "Frais", 1, 1, 1, 1, 4.50),
    ("Beurre doux", "Butter", 717, 0.8, 0.1, 81.1, "Frais", 1, 1, 1, 1, 9.80),
    ("Emmental râpé", "Cheddar Cheese", 380, 28.0, 1.5, 29.0, "Frais", 1, 1, 1, 1, 10.50),
    ("Comté AOP", "Gruyère", 417, 27.0, 0.5, 34.0, "Frais", 1, 1, 1, 1, 18.50),
    ("Mozzarella", "Mozzarella", 254, 18.0, 2.2, 19.0, "Frais", 1, 1, 1, 1, 8.90),
    ("Burrata", "Mozzarella", 265, 15.5, 2.0, 21.5, "Frais", 1, 1, 1, 1, 14.50),
    ("Parmesan râpé", "Parmesan", 402, 35.0, 0.0, 29.0, "Frais", 1, 1, 1, 1, 22.00),
    ("Feta AOP", "Feta", 264, 14.2, 4.1, 21.3, "Frais", 1, 1, 1, 1, 13.50),
    ("Halloumi", "Halloumi Cheese", 321, 21.5, 2.2, 25.0, "Frais", 1, 1, 1, 1, 16.90),
    ("Fromage de chèvre frais", "Goats Cheese", 185, 11.0, 2.5, 14.5, "Frais", 1, 1, 1, 1, 12.90),
    ("Bûche de chèvre", "Goats Cheese", 290, 18.5, 1.0, 23.5, "Frais", 1, 1, 1, 1, 13.50),
    ("Ricotta", "Ricotta", 174, 11.3, 3.0, 13.0, "Frais", 1, 1, 1, 1, 7.80),
    ("Mascarpone", "Mascarpone", 429, 4.8, 3.5, 44.0, "Frais", 1, 1, 1, 1, 11.20),
    ("Cottage cheese", "Cottage Cheese", 98, 11.1, 3.4, 4.3, "Frais", 1, 1, 1, 1, 8.50),
    ("Brie", "Brie", 334, 20.7, 0.5, 27.7, "Frais", 1, 1, 1, 1, 12.50),
    ("Tofu ferme nature", "Tofu", 144, 15.5, 2.0, 8.5, "Frais", 1, 1, 1, 1, 7.90),
    ("Tofu fumé", "Tofu", 175, 17.0, 2.2, 10.5, "Frais", 1, 1, 1, 1, 9.50),
    ("Tofu soyeux", "Tofu", 55, 5.2, 1.8, 2.9, "Frais", 1, 1, 1, 1, 6.90),
    ("Tempeh nature", "Tofu", 193, 19.0, 9.0, 11.0, "Frais", 1, 1, 1, 1, 12.50),
    ("Seitan", "Tofu", 145, 24.0, 7.5, 1.9, "Frais", 1, 1, 1, 1, 13.90),
    ("Falafels frais", "Chickpeas", 260, 11.0, 28.0, 11.5, "Frais", 1, 1, 1, 1, 10.50),
    ("Lardons fumés de porc", "Bacon", 270, 15.0, 1.0, 23.0, "Frais", 0, 0, 1, 0, 9.50),
    ("Jambon blanc sans couenne", "Ham", 107, 21.0, 0.8, 2.0, "Frais", 0, 0, 1, 0, 14.90),
    ("Chorizo doux", "Chorizo", 455, 24.0, 2.0, 38.0, "Frais", 0, 0, 1, 0, 16.50),
    ("Blanc de dinde en tranches", "Turkey", 102, 20.5, 1.2, 1.5, "Frais", 1, 0, 1, 1, 13.90),
    ("Pâte feuilletée prête à dérouler", "Puff Pastry", 385, 5.8, 39.0, 22.5, "Frais", 1, 1, 1, 1, 5.50),
    ("Pâte brisée prête à dérouler", "Shortcrust Pastry", 392, 6.0, 44.0, 21.0, "Frais", 1, 1, 1, 1, 5.20),
    ("Houmous frais", "Hummus", 230, 7.5, 14.0, 15.5, "Frais", 1, 1, 1, 1, 9.50),
    ("Gnocchi frais à poêler", "Gnocchi", 168, 4.2, 34.0, 1.2, "Frais", 1, 1, 1, 1, 4.60),

    # --- Épicerie (66) ---
    ("Riz basmati cru", "Basmati Rice", 350, 8.5, 77.0, 0.8, "Épicerie", 1, 1, 1, 1, 2.90),
    ("Riz complet cru", "Brown Rice", 355, 7.8, 74.0, 2.8, "Épicerie", 1, 1, 1, 1, 3.10),
    ("Riz arborio (risotto)", "Risotto Rice", 349, 6.8, 78.0, 0.6, "Épicerie", 1, 1, 1, 1, 3.80),
    ("Pâtes complètes crues", "Wholewheat Pasta", 345, 13.0, 66.0, 2.2, "Épicerie", 1, 1, 1, 1, 2.40),
    ("Spaghetti classiques crus", "Spaghetti", 359, 12.5, 72.0, 1.6, "Épicerie", 1, 1, 1, 1, 1.90),
    ("Penne rigate crues", "Penne Rigate", 359, 12.5, 72.0, 1.6, "Épicerie", 1, 1, 1, 1, 1.95),
    ("Tagliatelles", "Tagliatelle", 365, 13.0, 71.0, 2.5, "Épicerie", 1, 1, 1, 1, 2.80),
    ("Nouilles de riz", "Rice Noodles", 364, 3.4, 82.0, 0.6, "Épicerie", 1, 1, 1, 1, 4.50),
    ("Nouilles soba", "Noodles", 336, 14.0, 71.0, 1.0, "Épicerie", 1, 1, 1, 1, 6.90),
    ("Semoule de couscous moyenne", "Couscous", 356, 12.0, 72.5, 1.5, "Épicerie", 1, 1, 1, 1, 2.20),
    ("Quinoa cru", "Quinoa", 368, 14.1, 64.2, 6.1, "Épicerie", 1, 1, 1, 1, 6.50),
    ("Boulgour cru", "Bulgur Wheat", 342, 12.3, 75.9, 1.3, "Épicerie", 1, 1, 1, 1, 3.80),
    ("Polenta (semoule de maïs)", "Cornmeal", 362, 8.1, 76.9, 1.5, "Épicerie", 1, 1, 1, 1, 2.60),
    ("Flocons d'avoine", "Oats", 379, 13.5, 67.7, 6.5, "Épicerie", 1, 1, 1, 1, 2.30),
    ("Farine de blé T55", "Plain Flour", 364, 10.3, 76.3, 1.0, "Épicerie", 1, 1, 1, 1, 1.30),
    ("Maïzena (fécule de maïs)", "Cornflour", 381, 0.3, 91.0, 0.1, "Épicerie", 1, 1, 1, 1, 3.20),
    ("Lentilles vertes sèches", "Green Lentils", 332, 24.0, 52.0, 1.2, "Épicerie", 1, 1, 1, 1, 3.40),
    ("Lentilles corail sèches", "Red Lentils", 340, 25.0, 55.0, 1.4, "Épicerie", 1, 1, 1, 1, 4.20),
    ("Pois chiches en conserve égouttés", "Chickpeas", 139, 7.5, 20.0, 2.4, "Épicerie", 1, 1, 1, 1, 2.80),
    ("Haricots rouges en conserve égouttés", "Kidney Beans", 115, 7.8, 18.5, 0.6, "Épicerie", 1, 1, 1, 1, 2.90),
    ("Haricots noirs en conserve égouttés", "Black Beans", 118, 8.2, 19.0, 0.5, "Épicerie", 1, 1, 1, 1, 3.30),
    ("Haricots blancs en conserve égouttés", "Cannellini Beans", 110, 7.2, 18.0, 0.5, "Épicerie", 1, 1, 1, 1, 2.90),
    ("Maïs doux en conserve", "Sweetcorn", 86, 3.2, 18.7, 1.2, "Épicerie", 1, 1, 1, 1, 3.20),
    ("Tomates concassées en conserve", "Chopped Tomatoes", 24, 1.2, 4.2, 0.2, "Épicerie", 1, 1, 1, 1, 2.10),
    ("Coulis de tomate", "Passata", 32, 1.4, 5.5, 0.3, "Épicerie", 1, 1, 1, 1, 2.40),
    ("Concentré de tomate", "Tomato Puree", 82, 4.3, 18.9, 0.5, "Épicerie", 1, 1, 1, 1, 5.80),
    ("Tomates séchées à l'huile", "Sun-Dried Tomatoes", 213, 5.1, 23.0, 11.0, "Épicerie", 1, 1, 1, 1, 12.90),
    ("Lait de coco en conserve", "Coconut Milk", 185, 1.8, 3.0, 18.5, "Épicerie", 1, 1, 1, 1, 4.50),
    ("Thon au naturel en conserve", "Tuna", 116, 25.5, 0.0, 1.0, "Épicerie", 1, 0, 0, 1, 11.50),
    ("Sardines à l'huile d'olive", "Sardines", 208, 24.6, 0.0, 11.5, "Épicerie", 1, 0, 0, 1, 13.00),
    ("Filets de maquereau en conserve", "Mackerel", 215, 20.0, 0.5, 14.5, "Épicerie", 1, 0, 0, 1, 12.00),
    ("Huile d'olive vierge extra", "Olive Oil", 884, 0.0, 0.0, 100.0, "Épicerie", 1, 1, 1, 1, 9.80),
    ("Huile de colza", "Rapeseed Oil", 884, 0.0, 0.0, 100.0, "Épicerie", 1, 1, 1, 1, 3.80),
    ("Huile de sésame", "Sesame Oil", 884, 0.0, 0.0, 100.0, "Épicerie", 1, 1, 1, 1, 14.90),
    ("Vinaigre balsamique", "Balsamic Vinegar", 88, 0.5, 17.0, 0.0, "Épicerie", 1, 1, 1, 1, 6.20),
    ("Vinaigre de cidre", "Cider Vinegar", 21, 0.0, 0.9, 0.0, "Épicerie", 1, 1, 1, 1, 4.50),
    ("Sauce soja salée", "Soy Sauce", 53, 8.1, 4.9, 0.1, "Épicerie", 1, 1, 1, 1, 7.50),
    ("Sauce teriyaki", "Teriyaki Sauce", 89, 5.9, 15.6, 0.0, "Épicerie", 1, 1, 1, 1, 8.90),
    ("Sauce sriracha", "Sriracha", 93, 2.0, 19.0, 0.9, "Épicerie", 1, 1, 1, 1, 9.50),
    ("Pesto basilic", "Green Pesto", 415, 4.8, 5.5, 41.0, "Épicerie", 1, 1, 1, 1, 13.50),
    ("Tahini (purée de sésame)", "Tahini", 595, 17.0, 21.2, 53.8, "Épicerie", 1, 1, 1, 1, 14.50),
    ("Beurre de cacahuète naturel", "Peanut Butter", 588, 25.0, 20.0, 50.0, "Épicerie", 1, 1, 1, 1, 8.90),
    ("Moutarde de Dijon", "Dijon Mustard", 150, 7.0, 5.0, 11.0, "Épicerie", 1, 1, 1, 1, 4.90),
    ("Miel liquide", "Honey", 304, 0.3, 82.4, 0.0, "Épicerie", 1, 1, 1, 1, 11.50),
    ("Sirop d'érable", "Maple Syrup", 260, 0.0, 67.0, 0.1, "Épicerie", 1, 1, 1, 1, 18.00),
    ("Amandes entières", "Almonds", 579, 21.2, 21.6, 49.9, "Épicerie", 1, 1, 1, 1, 14.50),
    ("Noix de cajou", "Cashew Nuts", 553, 18.2, 30.2, 43.8, "Épicerie", 1, 1, 1, 1, 15.90),
    ("Noix de Grenoble", "Walnuts", 654, 15.2, 13.7, 65.2, "Épicerie", 1, 1, 1, 1, 16.50),
    ("Noisettes", "Hazelnuts", 628, 15.0, 16.7, 60.8, "Épicerie", 1, 1, 1, 1, 15.50),
    ("Cacahuètes grillées sans sel", "Peanuts", 567, 25.8, 16.1, 49.2, "Épicerie", 1, 1, 1, 1, 6.50),
    ("Graines de sésame", "Sesame Seed", 573, 17.7, 23.4, 49.7, "Épicerie", 1, 1, 1, 1, 9.90),
    ("Graines de chia", "Chia Seeds", 486, 16.5, 42.1, 30.7, "Épicerie", 1, 1, 1, 1, 12.90),
    ("Graines de courge", "Pumpkin Seeds", 559, 30.2, 10.7, 49.0, "Épicerie", 1, 1, 1, 1, 13.50),
    ("Graines de tournesol", "Sunflower Seeds", 584, 20.8, 20.0, 51.5, "Épicerie", 1, 1, 1, 1, 7.90),
    ("Pain complet tranché", "Wholemeal Bread", 247, 9.5, 44.0, 2.8, "Épicerie", 1, 1, 1, 1, 3.60),
    ("Pain pita complet", "Pita Bread", 262, 9.8, 51.0, 1.8, "Épicerie", 1, 1, 1, 1, 4.90),
    ("Tortillas de blé (wraps)", "Flour Tortillas", 310, 8.2, 52.0, 7.2, "Épicerie", 1, 1, 1, 1, 5.80),
    ("Olives noires dénoyautées", "Black Olives", 115, 0.8, 6.3, 10.7, "Épicerie", 1, 1, 1, 1, 7.50),
    ("Câpres", "Capers", 23, 2.4, 4.9, 0.9, "Épicerie", 1, 1, 1, 1, 14.00),
    ("Bouillon cube de légumes", "Vegetable Stock Cube", 245, 7.0, 28.0, 11.0, "Épicerie", 1, 1, 1, 1, 12.00),
    ("Curry en poudre", "Curry Powder", 325, 14.3, 55.8, 14.0, "Épicerie", 1, 1, 1, 1, 18.00),
    ("Paprika doux", "Paprika", 282, 14.1, 53.9, 12.9, "Épicerie", 1, 1, 1, 1, 16.00),
    ("Cumin moulu", "Cumin", 375, 17.8, 44.2, 22.3, "Épicerie", 1, 1, 1, 1, 18.00),
    ("Curcuma moulu", "Turmeric", 312, 9.7, 67.1, 3.3, "Épicerie", 1, 1, 1, 1, 17.00),
    ("Cannelle moulue", "Cinnamon", 247, 4.0, 80.6, 1.2, "Épicerie", 1, 1, 1, 1, 19.00),
    ("Chocolat noir 70%", "Dark Chocolate", 598, 7.8, 45.9, 42.6, "Épicerie", 1, 1, 1, 1, 12.50),

    # --- Surgelés (18) ---
    ("Petits pois surgelés", "Peas", 81, 5.4, 14.4, 0.4, "Surgelés", 1, 1, 1, 1, 2.90),
    ("Haricots verts extra-fins surgelés", "Green Beans", 31, 1.8, 7.0, 0.2, "Surgelés", 1, 1, 1, 1, 2.60),
    ("Épinards hachés surgelés", "Spinach", 24, 3.0, 3.2, 0.4, "Surgelés", 1, 1, 1, 1, 2.40),
    ("Brocolis en fleurettes surgelés", "Broccoli", 32, 2.8, 6.2, 0.4, "Surgelés", 1, 1, 1, 1, 2.80),
    ("Chou-fleur en fleurettes surgelé", "Cauliflower", 25, 1.9, 5.0, 0.3, "Surgelés", 1, 1, 1, 1, 2.50),
    ("Poêlée de légumes méditerranéens surgelée", "Mixed Vegetables", 48, 1.5, 6.5, 1.6, "Surgelés", 1, 1, 1, 1, 3.40),
    ("Poêlée asiatique surgelée", "Stir-fry Vegetables", 42, 1.8, 6.8, 0.9, "Surgelés", 1, 1, 1, 1, 3.60),
    ("Courge butternut en cubes surgelée", "Butternut Squash", 45, 1.0, 11.7, 0.1, "Surgelés", 1, 1, 1, 1, 2.90),
    ("Fèves pelées surgelées", "Broad Beans", 88, 7.6, 11.5, 0.7, "Surgelés", 1, 1, 1, 1, 4.90),
    ("Edamame écossés surgelés", "Soybeans", 121, 11.9, 8.9, 5.2, "Surgelés", 1, 1, 1, 1, 6.90),
    ("Fruits rouges mélangés surgelés", "Berries", 45, 0.8, 10.2, 0.3, "Surgelés", 1, 1, 1, 1, 6.50),
    ("Myrtilles surgelées", "Blueberries", 57, 0.7, 14.5, 0.3, "Surgelés", 1, 1, 1, 1, 7.90),
    ("Mangue en dés surgelée", "Mango", 60, 0.8, 15.0, 0.4, "Surgelés", 1, 1, 1, 1, 5.90),
    ("Filets de colin surgelés", "Haddock", 78, 17.5, 0.0, 0.6, "Surgelés", 1, 0, 0, 1, 10.90),
    ("Pavés de saumon surgelés", "Salmon", 208, 20.0, 0.0, 13.4, "Surgelés", 1, 0, 0, 1, 18.50),
    ("Dos de cabillaud surgelé", "Cod", 82, 18.0, 0.0, 0.7, "Surgelés", 1, 0, 0, 1, 15.50),
    ("Crevettes crues décortiquées surgelées", "Prawns", 85, 20.1, 0.0, 0.5, "Surgelés", 1, 0, 0, 1, 16.50),
    ("Steaks de soja surgelés", "Tofu", 160, 16.5, 7.5, 7.0, "Surgelés", 1, 1, 1, 1, 8.90),
]

NON_VEGAN_KEYWORDS = (
    "oeuf",
    "lait demi-écrémé",
    "yaourt",
    "fromage",
    "skyr",
    "crème fraîche",
    "beurre doux",
    "emmental",
    "comté",
    "mozzarella",
    "burrata",
    "parmesan",
    "feta",
    "halloumi",
    "chèvre",
    "ricotta",
    "mascarpone",
    "cottage",
    "brie",
    "pâte feuilletée",
    "pâte brisée",
    "miel",
)

GLUTEN_KEYWORDS = (
    "pâtes",
    "spaghetti",
    "penne",
    "tagliatelles",
    "nouilles soba",
    "semoule de couscous",
    "boulgour",
    "flocons d'avoine",
    "farine de blé",
    "pain complet",
    "pain pita",
    "tortillas de blé",
    "pâte feuilletée",
    "pâte brisée",
    "gnocchi",
    "sauce soja",
    "sauce teriyaki",
    "seitan",
)

LACTOSE_KEYWORDS = (
    "lait demi-écrémé",
    "yaourt",
    "fromage",
    "skyr",
    "crème fraîche",
    "beurre doux",
    "emmental",
    "comté",
    "mozzarella",
    "burrata",
    "parmesan",
    "feta",
    "halloumi",
    "chèvre",
    "ricotta",
    "mascarpone",
    "cottage",
    "brie",
    "pâte feuilletée",
    "pâte brisée",
)


def _resolve_ingredient_image(english_name: str) -> str:
    return f"https://www.themealdb.com/images/ingredients/{quote(english_name)}-Medium.png"


def _compute_extended_flags(
    name: str,
    carbs_per_100g: float,
    is_halal: int,
    is_vegetarien: int,
    is_sans_poisson: int,
    is_sans_porc: int,
) -> tuple[int, int, int, int, int]:
    """Compute (is_vegan, is_pescetarien, is_sans_gluten, is_sans_lactose, is_low_carb)."""
    lower = name.lower()
    is_vegan = 1 if (is_vegetarien == 1 and not any(k in lower for k in NON_VEGAN_KEYWORDS)) else 0
    is_pescetarien = 1 if (is_vegetarien == 1 or is_sans_poisson == 0) else 0
    is_sans_gluten = 0 if any(k in lower for k in GLUTEN_KEYWORDS) else 1
    is_sans_lactose = 0 if any(k in lower for k in LACTOSE_KEYWORDS) else 1
    is_low_carb = 1 if carbs_per_100g <= 12.0 else 0
    return is_vegan, is_pescetarien, is_sans_gluten, is_sans_lactose, is_low_carb


def _build_tags(flags: dict[str, int]) -> str:
    tags = [name for name, val in flags.items() if val]
    return json.dumps(tags, ensure_ascii=False)


def seed_database(db_path: Optional[Path] = None) -> tuple[int, int]:
    """Create or reset the SQLite database with stores and ~220 Ciqual ingredients."""
    target = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(str(target)) as conn:
        conn.execute("DROP TABLE IF EXISTS ingredients")
        conn.execute("DROP TABLE IF EXISTS stores")

        conn.execute(
            """
            CREATE TABLE stores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                price_multiplier REAL NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                kcal_per_100g REAL NOT NULL,
                protein_per_100g REAL NOT NULL,
                carbs_per_100g REAL NOT NULL,
                fat_per_100g REAL NOT NULL,
                aisle TEXT NOT NULL,
                is_halal INTEGER NOT NULL,
                is_vegetarien INTEGER NOT NULL,
                is_vegan INTEGER NOT NULL,
                is_pescetarien INTEGER NOT NULL,
                is_sans_porc INTEGER NOT NULL,
                is_sans_poisson INTEGER NOT NULL,
                is_sans_gluten INTEGER NOT NULL,
                is_sans_lactose INTEGER NOT NULL,
                is_low_carb INTEGER NOT NULL,
                tags TEXT NOT NULL,
                avg_price_per_kg REAL NOT NULL,
                image_url TEXT NOT NULL
            )
            """
        )

        conn.executemany(
            "INSERT INTO stores (name, price_multiplier) VALUES (?, ?)",
            STORES,
        )

        ingredient_rows = []
        for (
            name,
            english_name,
            kcal,
            protein,
            carbs,
            fat,
            aisle,
            is_halal,
            is_vegetarien,
            is_sans_poisson,
            is_sans_porc,
            avg_price,
        ) in INGREDIENTS:
            is_vegan, is_pescetarien, is_sans_gluten, is_sans_lactose, is_low_carb = _compute_extended_flags(
                name, carbs, is_halal, is_vegetarien, is_sans_poisson, is_sans_porc
            )
            flags_dict = {
                "halal": is_halal,
                "vegetarien": is_vegetarien,
                "vegan": is_vegan,
                "pescetarien": is_pescetarien,
                "sans_porc": is_sans_porc,
                "sans_poisson": is_sans_poisson,
                "sans_gluten": is_sans_gluten,
                "sans_lactose": is_sans_lactose,
                "low_carb": is_low_carb,
            }
            ingredient_rows.append(
                (
                    name,
                    kcal,
                    protein,
                    carbs,
                    fat,
                    aisle,
                    is_halal,
                    is_vegetarien,
                    is_vegan,
                    is_pescetarien,
                    is_sans_porc,
                    is_sans_poisson,
                    is_sans_gluten,
                    is_sans_lactose,
                    is_low_carb,
                    _build_tags(flags_dict),
                    avg_price,
                    _resolve_ingredient_image(english_name),
                )
            )

        conn.executemany(
            """
            INSERT INTO ingredients (
                name, kcal_per_100g, protein_per_100g, carbs_per_100g, fat_per_100g,
                aisle, is_halal, is_vegetarien, is_vegan, is_pescetarien,
                is_sans_porc, is_sans_poisson, is_sans_gluten, is_sans_lactose, is_low_carb,
                tags, avg_price_per_kg, image_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ingredient_rows,
        )
        conn.commit()

        store_count = conn.execute("SELECT COUNT(*) FROM stores").fetchone()[0]
        ing_count = conn.execute("SELECT COUNT(*) FROM ingredients").fetchone()[0]

    return int(store_count), int(ing_count)


if __name__ == "__main__":
    stores_n, ingredients_n = seed_database()
    print(f"Base initialisée : {stores_n} enseignes, {ingredients_n} ingrédients ({DEFAULT_DB_PATH}).")
