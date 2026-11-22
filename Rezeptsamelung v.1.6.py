import sys
import os
import json

def ist_zahl(variable):
    try:
        float(variable)
        return True
    except ValueError:
        return False


def korrekt_install(print_func):
    try:
        print_func("Korrekt installiert")
    except ValueError:
        print("your instalation of python isn't working corectly with this application")

instalationstatus = korrekt_install

print()
print(instalationstatus)
print()

print("Rezepte:")
print("Zimtschnecken, AmericanBrownies, After-Eight-Torte, Chili-Con-Carne")
print("")
rezept = input("Bitte geben Sie einen Rezeptnamen ein: ")

if rezept == "Zimtschnecken":
    print("36 Zimtschnecken sind eine Einheit:")
    menge = input("Bitte eine Menge (Einheit) in Form einer Zahl eingeben: ")
    if ist_zahl(menge):
        mengez = float(menge)
        print(200 * mengez, "g Butter")
        print(500 * mengez, "ml Milch")
        print(50 * mengez, "g Hefe, frisch")
        print("0,5 TL Salz")
        print(200 * mengez, "g Zucker (je nach Geschmack auch weniger)")
        print(800 * mengez, "g Mehl (Typ 405)")
        print(2 * mengez, "EL Zimt, gemahlen")
        print(1 * mengez, "Ei")
        print(0.5 * mengez, "TL Kardamom")
        print("")
        print("Zubereitung:")
        print("")
        print("Die Hälfte der Butter auf Zimmertemperatur erwärmen und die andere Hälfte in einem Topf")
        print("zerlassen und die Milch zugeben.")
        print("Die Hefe in eine große Backschüssel krümeln, etwas von der warmen Milchmischung zugeben und die")
        print("Hefe darin auflösen. Die restliche Milch, Salz, Zucker, den Kardamom und ca. 2/3 des Mehls")
        print("zugeben und zu einem glatten und geschmeidigen Teig verarbeiten.")
        print("Mehr Mehl zufügen. Der Teig ist fertig, wenn er sich leicht vom Schüsselrand löst.")
        print("Etwas Mehl über den Teig streuen und den Teig 30 Minuten gehen lassen.")
        print("Danach den Teig noch einige Minuten kneten und den Teig ausrollen. Vorsichtig die auf")
        print("Zimmertemperatur erwärmte Butter darauf verteilen, anschließend 1 - 2 cm dicke Schnecken formen.")
        print("Die Schnecken auf ein Backblech legen und nochmal 30 Minuten gehen lassen.")
        print("Anschließend die Zimtschnecken bei 250 °C Ober-/Unterhitze auf mittlerer Schiene 5 - 10 Minuten backen.")
        print("")
        print("")
        print(menge, "Portion(en)")
        print("")
        input("Enter zum Beenden des Programms drücken")
    else:
        print("Bitte geben Sie eine gültige Zahl ein.")
        input("Enter zum Beenden des Programms drücken")

elif rezept == "AmericanBrownies":
    print("Eine Einheit = 1 Blech")
    menge = input("Bitte eine Menge (Einheit) eingeben: ")
    if ist_zahl(menge):
        mengez = float(menge)
        print("")
        print("Für American Brownies benötigen Sie:")
        print(250 * mengez, "g weiche Butter")
        print(200 * mengez, "g Zucker")
        print(4 * mengez, "Eier")
        print(150 * mengez, "g Mehl")
        print(0.5 * mengez, "TL Backpulver")
        print("1 Prise Salz")
        print(100 * mengez, "g gehackte Walnusskerne")
        print(100 * mengez, "g Raspelschokolade Zartbitter")
        print(100 * mengez, "g Kakaoglasur")
        print("")
        print("Zubereitung:")
        print("Alles außer Kakaoglasur und Raspelschokolade Zartbitter verrühren.")
        print("Raspelschokolade Zartbitter schmelzen und mit Walnusskernen unter den Teig heben.")
        print("Auf ein Backblech geben und 30 Minuten bei 175 °C backen.")
        print("Nach dem Auskühlen mit Schokoglasur bestreichen und in kleine Rechtecke schneiden.")
        print("")
        print("")
        print(menge, "Portion(en)")
        print("")
        input("Enter zum Beenden des Programms drücken")
    else:
        print("Bitte geben Sie eine gültige Zahl ein.")
        input("Enter zum Beenden des Programms drücken")

elif rezept == "After-Eight-Torte":
    print("Eine Einheit = 1 Kuchen")
    menge = input("Bitte eine Menge (Einheit) eingeben: ")
    if ist_zahl(menge):
        mengez = float(menge)
        print("")
        print("Für After-Eight-Torte benötigen Sie:")
        print(2 * mengez, "Päckchen (à 200g) After Eight")
        print(850 * mengez, "ml Schlagsahne")
        print(80 * mengez, "g weiche Butter")
        print(80 * mengez, "g Zucker")
        print("1 EL Rum (optional)")
        print(100 * mengez, "g geraspelte Zartbitterschokolade")
        print(200 * mengez, "g gemahlene Mandeln")
        print(1 * mengez, "TL Backpulver")
        print(5 * mengez, "Eiweiß")
        print("")
        print("Zubereitung:")
        print("Für die After-Eight-Sahne die Täfelchen (8 Stück zurücklassen) mit Sahne aufkochen und über Nacht kalt stellen.")
        print("Für den Teig Butter und Zucker mit einem Handrührgerät schaumig rühren. Eigelb nach und nach unterrühren.")
        print("Schokolade mit den Mandeln und dem Backpulver mischen und unterrühren.")
        print("Eiweiß steif schlagen und in 2 Portionen locker unterheben. Den Teig in eine gefettete, mit Backpapier")
        print("ausgelegte Springform geben und im vorgeheizten Backofen bei 180 °C ca. 25 min. backen.")
        print("Den Tortenboden aus der Form lösen, das Backpapier abziehen und den Tortenboden auf einem Kuchenrost")
        print("auskühlen lassen. Die After-Eight-Sahne mit Sahne steif schlagen.")
        print("Die Masse leicht kuppelartig auf den Kuchenrost streichen.")
        print("Sahne steif schlagen, in einen Spritzbeutel mit Sterntülle füllen und die Torte mit")
        print("Schlagsahne verzieren. Mit After-Eight-Täfelchen garnieren und gut gekühlt servieren.")
        print("")
        print("Zubereitungszeit ca. 75 min.")
        print("Wartezeit ca. 10 h.")
        print("")
        print("")
        print(menge, "Portion(en)")
        print("")
        input("Enter zum Beenden des Programms drücken")
    else:
        print("Bitte geben Sie eine gültige Zahl ein.")
        input("Enter zum Beenden des Programms drücken")


# Chili-Con-Carne

elif rezept == "Chili-Con-Carne":
    print("1 Portion ist eine Einheit:")
    menge = input("Bitte eine Menge (Einheit) in Form einer Zahl eingeben: ")
    if ist_zahl(menge):
        mengez = float(menge)
        paprikaJaNein = input("Wenn mit Paprika bitte 1, wenn stattdessen mit Mais 0, wenn beides bitte 2 eingeben: ")

        # mit Paprika
        if paprikaJaNein == "1":
            print(0.35 * mengez, " Zwiebeln")
            print(0.35 * mengez, " Knoblauchzehen")
            print(0.35 * mengez, " Chilischoten")
            print(0.35 * mengez, " EL Öl")
            print(150 * mengez, " g gemischtes Hackfleisch")
            print("Salz")
            print("Pfeffer")
            print(0.25 * mengez, " grüne, gelbe und rote Paprikaschoten")
            print(120 * mengez, " g Tomaten")
            print(130 * mengez, " g Kidney-Bohnen")
            print(100 * mengez, " g weiße Bohnenkerne")
            print(0.125 * mengez, " L Gemüsebrühe")
            print(0.8 * mengez, " EL Tomatenmark")
            print(0.1 * mengez, " TL Paprikapulver edelsüß")
            print("0.5 TL Chilipulver")
            print("Etwas Petersilie")

            print("Zubereitung")

            print("Zwiebeln und Knoblauchzehen fein würfeln.")
            print("Chilis entkernen und fein hacken.")
            print("Zwiebeln, Knoblauch und Chilis in heißem Öl andünsten.")
            print("Hack zufügen und kräftig anbraten. Mit Salz und Pfeffer würzen.")
            print("")
            print("Paprika und Tomaten putzen, waschen und klein schneiden.")
            print("Bohnen abtropfen lassen.")
            print("Paprika, Tomaten und Bohnen zum Hack geben und mit der Brühe aufgießen.")
            print("Das Tomatenmark einrühren und mit Salz, Pfeffer, Paprika- und Chilipulver würzen.")
            print("Alles bei schwacher Hitze ca. 15-20 Minuten schmoren.")
            print(menge, "Portion(en)")
            input("Enter zum Beenden des Programms drücken")

        # ohne Paprika
        elif paprikaJaNein == "0":
            print(0.35 * mengez, " Zwiebeln")
            print(0.35 * mengez, " Knoblauchzehen")
            print(0.35 * mengez, " Chilischoten")
            print(0.35 * mengez, " EL Öl")
            print(150 * mengez, " g gemischtes Hackfleisch")
            print("Salz")
            print("Pfeffer")
            print(20 * mengez, " g Mais")
            print(120 * mengez, " g Tomaten")
            print(130 * mengez, " g Kidney-Bohnen")
            print(100 * mengez, " g weiße Bohnenkerne")
            print(0.125 * mengez, " L Gemüsebrühe")
            print(0.8 * mengez, " EL Tomatenmark")
            print(0.125 * mengez, " TL Paprikapulver edelsüß")
            print("0.5 TL Chilipulver")
            print("Etwas Petersilie")

            print("Zubereitung")

            print("Zwiebeln und Knoblauchzehen fein würfeln.")
            print("Chilis entkernen und fein hacken.")
            print("Zwiebeln, Knoblauch und Chilis in heißem Öl andünsten.")
            print("Hack zufügen und kräftig anbraten. Mit Salz und Pfeffer würzen.")
            print("")
            print("Tomaten putzen, waschen und klein schneiden.")
            print("Bohnen und Mais abtropfen lassen.")
            print("Tomaten, Mais und Bohnen zum Hack geben und mit der Brühe aufgießen.")
            print("Das Tomatenmark einrühren und mit Salz, Pfeffer, Paprika- und Chilipulver würzen.")
            print("Alles bei schwacher Hitze ca. 15-20 Minuten schmoren.")
            print(menge, "Portion(en)")
            input("Enter zum Beenden des Programms drücken")

        # für beides
        elif paprikaJaNein == "2":
            print(0.35 * mengez, " Zwiebeln")
            print(0.35 * mengez, " Knoblauchzehen")
            print(0.35 * mengez, " Chilischoten")
            print(0.35 * mengez, " EL Öl")
            print(150 * mengez, " g gemischtes Hackfleisch")
            print("Salz")
            print("Pfeffer")
            print(0.25 * mengez, " grüne, gelbe und rote Paprikaschoten")
            print(62.5 * mengez, " g Mais")
            print(120 * mengez, " g Tomaten")
            print(130 * mengez, " g Kidney-Bohnen")
            print(100 * mengez, " g weiße Bohnenkerne")
            print(0.125 * mengez, " L Gemüsebrühe")
            print(1 * mengez, " EL Tomatenmark")
            print(0.125 * mengez, " TL Paprikapulver edelsüß")
            print("0.5 TL Chilipulver")
            print("Etwas Petersilie")

            print("Zubereitung")

            print("Zwiebeln und Knoblauchzehen fein würfeln.")
            print("Chilis entkernen und fein hacken.")
            print("Zwiebeln, Knoblauch und Chilis in heißem Öl andünsten.")
            print("Hack zufügen und kräftig anbraten. Mit Salz und Pfeffer würzen.")
            print("")
            print("Paprika und Tomaten putzen, waschen und klein schneiden.")
            print("Bohnen und Mais abtropfen lassen.")
            print("Paprika, Tomaten, Mais und Bohnen zum Hack geben und mit der Brühe aufgießen.")
            print("Das Tomatenmark einrühren und mit Salz, Pfeffer, Paprika- und Chilipulver würzen.")
            print("Alles bei schwacher Hitze ca. 15-20 Minuten schmoren.")
            print(menge, "Portion(en)")
            input("Enter zum Beenden des Programms drücken")

        # bei fehlerhafter Eingabe
        else:
            print("Bitte nur 1, 0 oder 2 eingeben")

    else:
        print("Bitte geben Sie eine gültige Zahl ein.")
        input("Enter zum Beenden des Programms drücken")

# Chili-Con-Carne


else:
    print("Bitte geben Sie nur den Namen eines Rezepts ein.")
    input("Enter zum Beenden des Programms drücken.")

input("Enter zum Beenden des Programms drücken")
