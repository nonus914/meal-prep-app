"""Seed script creating backend/mealprep.db with Ciqual values, French supermarkets, extended diets, and food images."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import List, Optional, Tuple

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "mealprep.db"

STORES: List[Tuple[str, float]] = [
    ("Lidl", 0.85),
    ("Aldi", 0.87),
    ("Leclerc", 0.93),
    ("Intermarché", 0.98),
    ("Auchan", 1.02),
    ("Carrefour", 1.05),
]

# Base tuple format:
# (name, kcal, protein, carbs, fat, aisle, is_halal, is_vegetarien, is_sans_poisson, is_sans_porc, avg_price_per_kg)
IngredientTuple = Tuple[str, float, float, float, float, str, int, int, int, int, float]

INGREDIENTS: List[IngredientTuple] = [
    # --- Fruits & Légumes (30) ---
    ("Oignon jaune", 40, 1.1, 9.3, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 1.60),
    ("Ail", 149, 6.4, 33.1, 0.5, "Fruits & Légumes", 1, 1, 1, 1, 6.50),
    ("Échalote", 72, 2.5, 16.8, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 4.90),
    ("Carotte", 41, 0.9, 9.6, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 1.50),
    ("Tomate", 18, 0.9, 3.9, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.80),
    ("Tomate cerise", 24, 1.1, 4.6, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 5.20),
    ("Courgette", 17, 1.2, 3.1, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.30),
    ("Aubergine", 25, 1.0, 5.9, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.90),
    ("Poivron rouge", 31, 1.0, 6.0, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 3.50),
    ("Poivron vert", 20, 0.9, 4.6, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 3.10),
    ("Brocoli", 34, 2.8, 6.6, 0.4, "Fruits & Légumes", 1, 1, 1, 1, 3.20),
    ("Chou-fleur", 25, 1.9, 5.0, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.60),
    ("Épinards frais", 23, 2.9, 3.6, 0.4, "Fruits & Légumes", 1, 1, 1, 1, 4.80),
    ("Champignons de Paris", 22, 3.1, 3.3, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 4.50),
    ("Poireau", 31, 1.5, 6.2, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 2.40),
    ("Concombre", 15, 0.7, 3.6, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.20),
    ("Laitue romaine", 17, 1.2, 3.3, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 3.40),
    ("Haricots verts frais", 31, 1.8, 7.0, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 4.60),
    ("Pomme de terre", 77, 2.0, 17.5, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 1.45),
    ("Patate douce", 86, 1.6, 20.1, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.70),
    ("Avocat", 160, 2.0, 8.5, 14.7, "Fruits & Légumes", 1, 1, 1, 1, 6.20),
    ("Citron jaune", 29, 1.1, 9.3, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 3.00),
    ("Banane", 89, 1.1, 22.8, 0.3, "Fruits & Légumes", 1, 1, 1, 1, 1.90),
    ("Pomme", 52, 0.3, 13.8, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.40),
    ("Poire", 57, 0.4, 15.2, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.80),
    ("Orange", 47, 0.9, 11.8, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.30),
    ("Gingembre frais", 80, 1.8, 17.8, 0.8, "Fruits & Légumes", 1, 1, 1, 1, 8.50),
    ("Persil frais", 36, 3.0, 6.3, 0.8, "Fruits & Légumes", 1, 1, 1, 1, 14.00),
    ("Céleri branche", 16, 0.7, 3.0, 0.2, "Fruits & Légumes", 1, 1, 1, 1, 2.60),
    ("Courge butternut", 45, 1.0, 11.7, 0.1, "Fruits & Légumes", 1, 1, 1, 1, 2.20),

    # --- Boucherie/Poissonnerie (22) ---
    ("Blanc de poulet", 121, 23.0, 0.0, 2.6, "Boucherie/Poissonnerie", 1, 0, 1, 1, 10.90),
    ("Cuisse de poulet", 172, 19.5, 0.0, 10.2, "Boucherie/Poissonnerie", 1, 0, 1, 1, 6.90),
    ("Escalope de dinde", 111, 24.0, 0.0, 1.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 11.50),
    ("Steak haché boeuf 5% MG", 137, 21.0, 0.0, 5.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 14.50),
    ("Steak haché boeuf 15% MG", 215, 19.0, 0.0, 15.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 11.90),
    ("Boeuf à braiser (bourguignon)", 148, 21.5, 0.0, 6.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 13.80),
    ("Émincé de boeuf", 142, 22.0, 0.0, 5.8, "Boucherie/Poissonnerie", 1, 0, 1, 1, 15.90),
    ("Gigot d'agneau", 198, 20.0, 0.0, 13.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 17.50),
    ("Escalope de veau", 126, 21.5, 0.0, 4.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 21.00),
    ("Magret de canard", 201, 18.5, 0.0, 14.0, "Boucherie/Poissonnerie", 1, 0, 1, 1, 18.90),
    ("Filet mignon de porc", 143, 21.5, 0.0, 6.0, "Boucherie/Poissonnerie", 0, 0, 1, 0, 11.90),
    ("Côte de porc", 210, 19.5, 0.0, 14.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 8.90),
    ("Échine de porc", 232, 18.0, 0.0, 17.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 7.90),
    ("Saucisse de Toulouse", 295, 14.5, 1.5, 25.5, "Boucherie/Poissonnerie", 0, 0, 1, 0, 9.80),
    ("Merguez boeuf/agneau", 265, 15.5, 2.0, 21.5, "Boucherie/Poissonnerie", 1, 0, 1, 1, 10.90),
    ("Pavé de saumon", 208, 20.0, 0.0, 13.4, "Boucherie/Poissonnerie", 1, 0, 0, 1, 22.90),
    ("Filet de cabillaud", 82, 18.0, 0.0, 0.7, "Boucherie/Poissonnerie", 1, 0, 0, 1, 17.90),
    ("Filet de colin d'Alaska", 78, 17.5, 0.0, 0.6, "Boucherie/Poissonnerie", 1, 0, 0, 1, 12.50),
    ("Filet de maquereau", 205, 19.0, 0.0, 13.9, "Boucherie/Poissonnerie", 1, 0, 0, 1, 11.90),
    ("Crevettes décortiquées cuites", 99, 21.0, 0.9, 1.1, "Boucherie/Poissonnerie", 1, 0, 0, 1, 18.50),
    ("Filet de truite", 148, 20.5, 0.0, 7.2, "Boucherie/Poissonnerie", 1, 0, 0, 1, 16.90),
    ("Aiguillettes de poulet", 118, 23.2, 0.0, 2.2, "Boucherie/Poissonnerie", 1, 0, 1, 1, 11.90),

    # --- Frais (24) ---
    ("Oeufs frais", 143, 12.6, 0.7, 9.5, "Frais", 1, 1, 1, 1, 4.50),
    ("Lait demi-écrémé", 46, 3.2, 4.8, 1.6, "Frais", 1, 1, 1, 1, 1.10),
    ("Yaourt nature 0%", 42, 4.5, 5.2, 0.2, "Frais", 1, 1, 1, 1, 2.40),
    ("Fromage blanc 0%", 48, 8.0, 3.8, 0.2, "Frais", 1, 1, 1, 1, 2.60),
    ("Skyr nature", 62, 10.0, 4.0, 0.2, "Frais", 1, 1, 1, 1, 4.90),
    ("Crème fraîche liquide 30%", 292, 2.2, 2.8, 30.0, "Frais", 1, 1, 1, 1, 4.80),
    ("Crème fraîche légère 15%", 162, 2.6, 3.8, 15.0, "Frais", 1, 1, 1, 1, 4.20),
    ("Beurre doux", 717, 0.8, 0.1, 81.1, "Frais", 1, 1, 1, 1, 9.80),
    ("Emmental râpé", 380, 28.0, 1.5, 29.0, "Frais", 1, 1, 1, 1, 10.50),
    ("Mozzarella", 254, 18.0, 2.2, 19.0, "Frais", 1, 1, 1, 1, 8.90),
    ("Parmesan râpé", 402, 35.0, 0.0, 29.0, "Frais", 1, 1, 1, 1, 22.00),
    ("Feta AOP", 264, 14.2, 4.1, 21.3, "Frais", 1, 1, 1, 1, 13.50),
    ("Fromage de chèvre frais", 185, 11.0, 2.5, 14.5, "Frais", 1, 1, 1, 1, 12.90),
    ("Ricotta", 174, 11.3, 3.0, 13.0, "Frais", 1, 1, 1, 1, 7.80),
    ("Cottage cheese", 98, 11.1, 3.4, 4.3, "Frais", 1, 1, 1, 1, 8.50),
    ("Tofu ferme nature", 144, 15.5, 2.0, 8.5, "Frais", 1, 1, 1, 1, 7.90),
    ("Tofu soyeux", 55, 5.2, 1.8, 2.9, "Frais", 1, 1, 1, 1, 6.90),
    ("Lardons fumés de porc", 270, 15.0, 1.0, 23.0, "Frais", 0, 0, 1, 0, 9.50),
    ("Jambon blanc sans couenne", 107, 21.0, 0.8, 2.0, "Frais", 0, 0, 1, 0, 14.90),
    ("Blanc de dinde en tranches", 102, 20.5, 1.2, 1.5, "Frais", 1, 0, 1, 1, 13.90),
    ("Pâte feuilletée prête à dérouler", 385, 5.8, 39.0, 22.5, "Frais", 1, 1, 1, 1, 5.50),
    ("Pâte brisée prête à dérouler", 392, 6.0, 44.0, 21.0, "Frais", 1, 1, 1, 1, 5.20),
    ("Houmous frais", 230, 7.5, 14.0, 15.5, "Frais", 1, 1, 1, 1, 9.50),
    ("Gnocchi frais à poêler", 168, 4.2, 34.0, 1.2, "Frais", 1, 1, 1, 1, 4.60),

    # --- Épicerie (34) ---
    ("Riz basmati cru", 350, 8.5, 77.0, 0.8, "Épicerie", 1, 1, 1, 1, 2.90),
    ("Riz complet cru", 355, 7.8, 74.0, 2.8, "Épicerie", 1, 1, 1, 1, 3.10),
    ("Pâtes complètes crues", 345, 13.0, 66.0, 2.2, "Épicerie", 1, 1, 1, 1, 2.40),
    ("Spaghetti classiques crus", 359, 12.5, 72.0, 1.6, "Épicerie", 1, 1, 1, 1, 1.90),
    ("Penne rigate crues", 359, 12.5, 72.0, 1.6, "Épicerie", 1, 1, 1, 1, 1.95),
    ("Semoule de couscous moyenne", 356, 12.0, 72.5, 1.5, "Épicerie", 1, 1, 1, 1, 2.20),
    ("Quinoa cru", 368, 14.1, 64.2, 6.1, "Épicerie", 1, 1, 1, 1, 6.50),
    ("Boulgour cru", 342, 12.3, 75.9, 1.3, "Épicerie", 1, 1, 1, 1, 3.80),
    ("Flocons d'avoine", 379, 13.5, 67.7, 6.5, "Épicerie", 1, 1, 1, 1, 2.30),
    ("Farine de blé T55", 364, 10.3, 76.3, 1.0, "Épicerie", 1, 1, 1, 1, 1.30),
    ("Lentilles vertes sèches", 332, 24.0, 52.0, 1.2, "Épicerie", 1, 1, 1, 1, 3.40),
    ("Lentilles corail sèches", 340, 25.0, 55.0, 1.4, "Épicerie", 1, 1, 1, 1, 4.20),
    ("Pois chiches en conserve égouttés", 139, 7.5, 20.0, 2.4, "Épicerie", 1, 1, 1, 1, 2.80),
    ("Haricots rouges en conserve égouttés", 115, 7.8, 18.5, 0.6, "Épicerie", 1, 1, 1, 1, 2.90),
    ("Haricots blancs en conserve égouttés", 110, 7.2, 18.0, 0.5, "Épicerie", 1, 1, 1, 1, 2.90),
    ("Maïs doux en conserve", 86, 3.2, 18.7, 1.2, "Épicerie", 1, 1, 1, 1, 3.20),
    ("Tomates concassées en conserve", 24, 1.2, 4.2, 0.2, "Épicerie", 1, 1, 1, 1, 2.10),
    ("Coulis de tomate", 32, 1.4, 5.5, 0.3, "Épicerie", 1, 1, 1, 1, 2.40),
    ("Concentré de tomate", 82, 4.3, 18.9, 0.5, "Épicerie", 1, 1, 1, 1, 5.80),
    ("Lait de coco en conserve", 185, 1.8, 3.0, 18.5, "Épicerie", 1, 1, 1, 1, 4.50),
    ("Thon au naturel en conserve", 116, 25.5, 0.0, 1.0, "Épicerie", 1, 0, 0, 1, 11.50),
    ("Sardines à l'huile d'olive", 208, 24.6, 0.0, 11.5, "Épicerie", 1, 0, 0, 1, 13.00),
    ("Huile d'olive vierge extra", 884, 0.0, 0.0, 100.0, "Épicerie", 1, 1, 1, 1, 9.80),
    ("Huile de colza", 884, 0.0, 0.0, 100.0, "Épicerie", 1, 1, 1, 1, 3.80),
    ("Vinaigre balsamique", 88, 0.5, 17.0, 0.0, "Épicerie", 1, 1, 1, 1, 6.20),
    ("Sauce soja salée", 53, 8.1, 4.9, 0.1, "Épicerie", 1, 1, 1, 1, 7.50),
    ("Moutarde de Dijon", 150, 7.0, 5.0, 11.0, "Épicerie", 1, 1, 1, 1, 4.90),
    ("Miel liquide", 304, 0.3, 82.4, 0.0, "Épicerie", 1, 1, 1, 1, 11.50),
    ("Amandes entières", 579, 21.2, 21.6, 49.9, "Épicerie", 1, 1, 1, 1, 14.50),
    ("Noix de cajou", 553, 18.2, 30.2, 43.8, "Épicerie", 1, 1, 1, 1, 15.90),
    ("Graines de sésame", 573, 17.7, 23.4, 49.7, "Épicerie", 1, 1, 1, 1, 9.90),
    ("Pain complet tranché", 247, 9.5, 44.0, 2.8, "Épicerie", 1, 1, 1, 1, 3.60),
    ("Tortillas de blé (wraps)", 310, 8.2, 52.0, 7.2, "Épicerie", 1, 1, 1, 1, 5.80),
    ("Bouillon cube de légumes", 245, 7.0, 28.0, 11.0, "Épicerie", 1, 1, 1, 1, 12.00),

    # --- Surgelés (10) ---
    ("Petits pois surgelés", 81, 5.4, 14.4, 0.4, "Surgelés", 1, 1, 1, 1, 2.90),
    ("Haricots verts extra-fins surgelés", 31, 1.8, 7.0, 0.2, "Surgelés", 1, 1, 1, 1, 2.60),
    ("Épinards hachés surgelés", 24, 3.0, 3.2, 0.4, "Surgelés", 1, 1, 1, 1, 2.40),
    ("Brocolis en fleurettes surgelés", 32, 2.8, 6.2, 0.4, "Surgelés", 1, 1, 1, 1, 2.80),
    ("Poêlée de légumes méditerranéens surgelée", 48, 1.5, 6.5, 1.6, "Surgelés", 1, 1, 1, 1, 3.40),
    ("Edamame écossés surgelés", 121, 11.9, 8.9, 5.2, "Surgelés", 1, 1, 1, 1, 6.90),
    ("Fruits rouges mélangés surgelés", 45, 0.8, 10.2, 0.3, "Surgelés", 1, 1, 1, 1, 6.50),
    ("Filets de colin surgelés", 78, 17.5, 0.0, 0.6, "Surgelés", 1, 0, 0, 1, 10.90),
    ("Crevettes crues décortiquées surgelées", 85, 20.1, 0.0, 0.5, "Surgelés", 1, 0, 0, 1, 16.50),
    ("Mangue en dés surgelée", 60, 0.8, 15.0, 0.4, "Surgelés", 1, 1, 1, 1, 5.90),
]

NON_VEGAN_KEYWORDS = (
    "oeufs",
    "lait demi-écrémé",
    "yaourt",
    "fromage",
    "skyr",
    "crème fraîche",
    "beurre",
    "emmental",
    "mozzarella",
    "parmesan",
    "feta",
    "chèvre",
    "ricotta",
    "cottage",
    "pâte feuilletée",
    "pâte brisée",
    "miel",
)

GLUTEN_KEYWORDS = (
    "pâtes",
    "spaghetti",
    "penne",
    "semoule",
    "boulgour",
    "flocons d'avoine",
    "farine de blé",
    "pain complet",
    "tortillas de blé",
    "pâte feuilletée",
    "pâte brisée",
    "gnocchi",
    "sauce soja salée",
)

LACTOSE_KEYWORDS = (
    "lait demi-écrémé",
    "yaourt",
    "fromage",
    "skyr",
    "crème fraîche",
    "beurre",
    "emmental",
    "mozzarella",
    "parmesan",
    "feta",
    "chèvre",
    "ricotta",
    "cottage",
    "pâte feuilletée",
    "pâte brisée",
)

# Verified Unsplash food photo IDs mapped by ingredient keyword or aisle
PHOTO_BY_KEYWORD = [
    (("poulet", "dinde"), "https://images.unsplash.com/photo-1604503468506-a8da13d82791?auto=format&fit=crop&w=300&h=300&q=80"),
    (("boeuf", "steak", "agneau", "veau", "canard", "merguez"), "https://images.unsplash.com/photo-1603048297172-c92544798d5a?auto=format&fit=crop&w=300&h=300&q=80"),
    (("porc", "lardons", "jambon", "saucisse"), "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=300&h=300&q=80"),
    (("saumon", "truite", "cabillaud", "colin", "maquereau", "thon", "sardines"), "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=300&h=300&q=80"),
    (("crevettes",), "https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=300&h=300&q=80"),
    (("oeufs",), "https://images.unsplash.com/photo-1582722872445-44dc5f7e3c8f?auto=format&fit=crop&w=300&h=300&q=80"),
    (("tofu", "edamame", "houmous"), "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=300&h=300&q=80"),
    (("lait ", "yaourt", "fromage", "skyr", "crème", "beurre", "emmental", "mozzarella", "parmesan", "feta", "ricotta", "cottage"), "https://images.unsplash.com/photo-1486297678162-eb2a19b0a32d?auto=format&fit=crop&w=300&h=300&q=80"),
    (("riz", "quinoa", "semoule", "boulgour", "flocons"), "https://images.unsplash.com/photo-1586201375761-83865001e31c?auto=format&fit=crop&w=300&h=300&q=80"),
    (("pâtes", "spaghetti", "penne", "gnocchi"), "https://images.unsplash.com/photo-1551462147-ff29053bfc14?auto=format&fit=crop&w=300&h=300&q=80"),
    (("lentilles", "pois chiches", "haricots"), "https://images.unsplash.com/photo-1515543904379-3d757afe72e4?auto=format&fit=crop&w=300&h=300&q=80"),
    (("tomate", "coulis"), "https://images.unsplash.com/photo-1546094096-0df4bcaaa337?auto=format&fit=crop&w=300&h=300&q=80"),
    (("avocat",), "https://images.unsplash.com/photo-1523049673857-eb18f1d7b578?auto=format&fit=crop&w=300&h=300&q=80"),
    (("banane", "pomme", "poire", "orange", "citron", "mangue", "fruits rouges"), "https://images.unsplash.com/photo-1619566636858-adf3ef46400b?auto=format&fit=crop&w=300&h=300&q=80"),
    (("brocoli", "épinards", "courgette", "carotte", "poivron", "haricots verts", "laitue", "concombre", "poireau"), "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=300&h=300&q=80"),
    (("pomme de terre", "patate douce", "oignon", "ail", "échalote", "champignons"), "https://images.unsplash.com/photo-1518977676601-b53f82aba655?auto=format&fit=crop&w=300&h=300&q=80"),
    (("huile", "vinaigre", "sauce soja", "moutarde", "miel", "lait de coco"), "https://images.unsplash.com/photo-1474979266404-7eaacbcd87c5?auto=format&fit=crop&w=300&h=300&q=80"),
    (("amandes", "noix", "graines"), "https://images.unsplash.com/photo-1508061253366-f7da158b6d46?auto=format&fit=crop&w=300&h=300&q=80"),
]

PHOTO_BY_AISLE = {
    "Fruits & Légumes": "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=300&h=300&q=80",
    "Boucherie/Poissonnerie": "https://images.unsplash.com/photo-1604503468506-a8da13d82791?auto=format&fit=crop&w=300&h=300&q=80",
    "Frais": "https://images.unsplash.com/photo-1486297678162-eb2a19b0a32d?auto=format&fit=crop&w=300&h=300&q=80",
    "Épicerie": "https://images.unsplash.com/photo-1586201375761-83865001e31c?auto=format&fit=crop&w=300&h=300&q=80",
    "Surgelés": "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=300&h=300&q=80",
}


def _resolve_ingredient_image(name: str, aisle: str) -> str:
    lower = name.lower()
    for keywords, url in PHOTO_BY_KEYWORD:
        if any(kw in lower for kw in keywords):
            return url
    return PHOTO_BY_AISLE.get(
        aisle,
        "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=300&h=300&q=80",
    )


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
    """Create or reset the SQLite database with stores and ~120 Ciqual ingredients."""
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
                    _resolve_ingredient_image(name, aisle),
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
