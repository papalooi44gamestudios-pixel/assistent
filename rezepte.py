"""Rezeptsammlung Modul"""

def ist_zahl(variable):
    try:
        float(variable)
        return True
    except ValueError:
        return False


def get_rezepte():
    """Gibt die verfügbaren Rezepte zurück"""
    return ["Zimtschnecken", "AmericanBrownies", "After-Eight-Torte", "Chili-Con-Carne"]


def get_rezept_zutaten(rezept, menge):
    """Gibt die Zutaten für ein Rezept zurück"""
    menge_z = float(menge)
    
    if rezept == "Zimtschnecken":
        return {
            "name": "36 Zimtschnecken",
            "zutaten": [
                f"{200 * menge_z} g Butter",
                f"{500 * menge_z} ml Milch",
                f"{50 * menge_z} g Hefe, frisch",
                "0,5 TL Salz",
                f"{200 * menge_z} g Zucker (je nach Geschmack auch weniger)",
                f"{800 * menge_z} g Mehl (Typ 405)",
                f"{2 * menge_z} EL Zimt, gemahlen",
                f"{1 * menge_z} Ei",
                f"{0.5 * menge_z} TL Kardamom",
            ],
            "zubereitung": [
                "Die Hälfte der Butter auf Zimmertemperatur erwärmen und die andere Hälfte in einem Topf zerlassen und die Milch zugeben.",
                "Die Hefe in eine große Backschüssel krümeln, etwas von der warmen Milchmischung zugeben und die Hefe darin auflösen.",
                "Die restliche Milch, Salz, Zucker, den Kardamom und ca. 2/3 des Mehls zugeben und zu einem glatten und geschmeidigen Teig verarbeiten.",
                "Mehr Mehl zufügen. Der Teig ist fertig, wenn er sich leicht vom Schüsselrand löst.",
                "Etwas Mehl über den Teig streuen und den Teig 30 Minuten gehen lassen.",
                "Danach den Teig noch einige Minuten kneten und den Teig ausrollen.",
                "Vorsichtig die auf Zimmertemperatur erwärmte Butter darauf verteilen, anschließend 1 - 2 cm dicke Schnecken formen.",
                "Die Schnecken auf ein Backblech legen und nochmal 30 Minuten gehen lassen.",
                "Anschließend die Zimtschnecken bei 250 °C Ober-/Unterhitze auf mittlerer Schiene 5 - 10 Minuten backen.",
            ]
        }
    
    elif rezept == "AmericanBrownies":
        return {
            "name": "American Brownies (1 Blech)",
            "zutaten": [
                f"{250 * menge_z} g weiche Butter",
                f"{200 * menge_z} g Zucker",
                f"{4 * menge_z} Eier",
                f"{150 * menge_z} g Mehl",
                f"{0.5 * menge_z} TL Backpulver",
                "1 Prise Salz",
                f"{100 * menge_z} g gehackte Walnusskerne",
                f"{100 * menge_z} g Raspelschokolade Zartbitter",
                f"{100 * menge_z} g Kakaoglasur",
            ],
            "zubereitung": [
                "Alles außer Kakaoglasur und Raspelschokolade Zartbitter verrühren.",
                "Raspelschokolade Zartbitter schmelzen und mit Walnusskernen unter den Teig heben.",
                "Auf ein Backblech geben und 30 Minuten bei 175 °C backen.",
                "Nach dem Auskühlen mit Schokoglasur bestreichen und in kleine Rechtecke schneiden.",
            ]
        }
    
    elif rezept == "After-Eight-Torte":
        return {
            "name": "After-Eight-Torte (1 Kuchen)",
            "zutaten": [
                f"{2 * menge_z} Päckchen (à 200g) After Eight",
                f"{850 * menge_z} ml Schlagsahne",
                f"{80 * menge_z} g weiche Butter",
                f"{80 * menge_z} g Zucker",
                "1 EL Rum (optional)",
                f"{100 * menge_z} g geraspelte Zartbitterschokolade",
                f"{200 * menge_z} g gemahlene Mandeln",
                f"{1 * menge_z} TL Backpulver",
                f"{5 * menge_z} Eiweiß",
            ],
            "zubereitung": [
                "Für die After-Eight-Sahne die Täfelchen (8 Stück zurücklassen) mit Sahne aufkochen und über Nacht kalt stellen.",
                "Für den Teig Butter und Zucker mit einem Handrührgerät schaumig rühren. Eigelb nach und nach unterrühren.",
                "Schokolade mit den Mandeln und dem Backpulver mischen und unterrühren.",
                "Eiweiß steif schlagen und in 2 Portionen locker unterheben.",
                "Den Teig in eine gefettete, mit Backpapier ausgelegte Springform geben und im vorgeheizten Backofen bei 180 °C ca. 25 min. backen.",
                "Den Tortenboden aus der Form lösen, das Backpapier abziehen und den Tortenboden auf einem Kuchenrost auskühlen lassen.",
                "Die After-Eight-Sahne mit Sahne steif schlagen.",
                "Die Masse leicht kuppelartig auf den Kuchenrost streichen.",
                "Sahne steif schlagen, in einen Spritzbeutel mit Sterntülle füllen und die Torte mit Schlagsahne verzieren.",
                "Mit After-Eight-Täfelchen garnieren und gut gekühlt servieren.",
                "Zubereitungszeit ca. 75 min., Wartezeit ca. 10 h.",
            ]
        }
    
    elif rezept == "Chili-Con-Carne":
        return {
            "name": "Chili-Con-Carne (1 Portion)",
            "zutaten": [
                f"{0.35 * menge_z} Zwiebeln",
                f"{0.35 * menge_z} Knoblauchzehen",
                f"{0.35 * menge_z} Chilischoten",
                f"{0.35 * menge_z} EL Öl",
                f"{150 * menge_z} g gemischtes Hackfleisch",
                "Salz",
                "Pfeffer",
                f"{0.25 * menge_z} grüne, gelbe und rote Paprikaschoten",
                f"{120 * menge_z} g Tomaten",
                f"{130 * menge_z} g Kidney-Bohnen",
                f"{100 * menge_z} g weiße Bohnenkerne",
                f"{0.125 * menge_z} L Gemüsebrühe",
                f"{0.8 * menge_z} EL Tomatenmark",
                f"{0.1 * menge_z} TL Paprikapulver edelsüß",
                "0.5 TL Chilipulver",
                "Etwas Petersilie",
            ],
            "zubereitung": [
                "Zwiebeln und Knoblauchzehen fein würfeln.",
                "Chilis entkernen und fein hacken.",
                "Zwiebeln, Knoblauch und Chilis in heißem Öl andünsten.",
                "Hack zufügen und kräftig anbraten. Mit Salz und Pfeffer würzen.",
                "Paprika und Tomaten putzen, waschen und klein schneiden.",
                "Bohnen abtropfen lassen.",
                "Paprika, Tomaten und Bohnen zum Hack geben und mit der Brühe aufgießen.",
                "Das Tomatenmark einrühren und mit Salz, Pfeffer, Paprika- und Chilipulver würzen.",
                "Alles bei schwacher Hitze ca. 15-20 Minuten schmoren.",
            ]
        }
    
    return None


def format_rezept(rezept_data):
    """Formatiert ein Rezept für die Ausgabe"""
    if not rezept_data:
        return "Rezept nicht gefunden."
    
    output = f"\n{'='*50}\n"
    output += f"{rezept_data['name']}\n"
    output += f"{'='*50}\n\n"
    
    output += "ZUTATEN:\n"
    output += "-" * 30 + "\n"
    for zutat in rezept_data['zutaten']:
        output += f"• {zutat}\n"
    
    output += "\nZUBEREITUNG:\n"
    output += "-" * 30 + "\n"
    for i, schritt in enumerate(rezept_data['zubereitung'], 1):
        output += f"{i}. {schritt}\n"
    
    output += f"{'='*50}\n"
    return output


def list_rezepte_text():
    """Gibt eine formatierte Liste aller Rezepte zurück"""
    rezepte_list = get_rezepte()
    return f"Verfügbare Rezepte: {', '.join(rezepte_list)}"
