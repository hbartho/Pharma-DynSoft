# -*- coding: utf-8 -*-
"""Contenu des manuels utilisateur DynPharma (pharmacy) et DynShop (shop)."""


def chapters(kind):
    P = kind == "pharmacy"
    app = "DynPharma" if P else "DynShop"
    com = "la pharmacie" if P else "la boutique"
    art, arts = ("produit", "produits") if P else ("article", "articles")
    Arts = arts.capitalize()
    adm, ven = ("Administrateur", "Pharmacien") if P else ("Gérant", "Vendeur")
    le_adm = "l'administrateur" if P else "le gérant"
    de_adm = "de l'administrateur" if P else "du gérant"
    menu_arts = "Produits" if P else "Articles"

    def ch(title, *blocks):
        return {"title": title, "blocks": list(blocks)}

    presentation = ch(
        "Présentation de l'application",
        ("p", f"{app} est une application complète de gestion de {'pharmacie' if P else 'boutique (alimentation, quincaillerie, bazar, supérette…)'}. "
              "Elle fonctionne dans le navigateur sur ordinateur, tablette et téléphone, et continue de fonctionner "
              "pendant une coupure d'internet (application web progressive — PWA)."),
        ("ul", [f"<b>Ventes</b> : caisse avec recherche par nom ou code-barres, plusieurs modes de paiement, paiement mixte, rabais, ventes à crédit"
                + ("" if P else ", vente au poids (kg, litre…)"),
                f"<b>Stock</b> : {arts}, catégories{'' if P else ' et rayons'}, lots, alertes de stock bas"
                + (" et de péremption" if P else "") + ", pertes, inventaire physique",
                "<b>Approvisionnements</b> : achats fournisseurs saisis ou importés (CSV / Excel), calcul automatique des prix de vente",
                "<b>Finances</b> : dettes clients, solde fournisseurs (dettes et avoirs), rapports et résumé comptable"
                + (", créances des assureurs" if P else ""),
                "<b>Équipe</b> : utilisateurs avec accès personnalisés, planification et shifts de caisse"]),
        ("h", "Règles de calcul des prix"),
        ("ul", ["<b>Prix de cession (HT)</b> : prix d'achat auprès du fournisseur. Tous les totaux d'approvisionnement sont calculés sur ce prix.",
                "<b>Prix public</b> : prix de vente au client, calculé automatiquement : Prix public = Prix de cession × Coefficient de marge (1,4 par défaut).",
                "Le coefficient de marge est défini par catégorie et modifiable par l'administrateur. Un prix public différent peut être saisi lors d'un approvisionnement."]),
        ("p", "La devise par défaut est le Franc Guinéen (GNF), modifiable dans les Paramètres."),
    )
    roles_rows = [["Fonctionnalité", adm, ven, "Caissier"],
                  ["Tableau de bord", "Oui", "Oui", "Oui"],
                  ["Ventes / Caisse", "Oui", "Oui", "Oui"],
                  ["Approvisionnements (saisie)", "Oui", "Oui", "Oui"],
                  ["Validation des approvisionnements", "Oui", "Oui", "—"],
                  ["Clients", "Oui", "Oui", "Oui"],
                  ["Pertes (déclaration)", "Oui", "Oui", "Oui"],
                  [f"{Arts} et mouvements de stock", "Oui", "Oui", "—"],
                  ["Fournisseurs", "Oui", "Oui", "—"],
                  ["Rapports", "Oui", "Oui", "—"],
                  ["Inventaire physique", "Oui", "—", "—"]]
    if P:
        roles_rows.insert(6, ["Clients assurés", "Oui", "Oui", "Oui"])
    roles_rows += [["Dettes clients, solde fournisseurs" + (", soldes assureurs" if P else ""), "Oui", "—", "—"],
                   ["Codes promo, règles et historique des rabais", "Oui", "—", "—"],
                   ["Planification et historique des shifts", "Oui", "—", "—"],
                   ["Gestion des prix, modes de paiement", "Oui", "—", "—"],
                   ["Utilisateurs et paramètres", "Oui", "—", "—"]]
    roles = ch(
        "Rôles et accès",
        ("p", "Chaque utilisateur possède un rôle qui détermine les pages auxquelles il a accès par défaut :"),
        ("table", roles_rows),
        ("p", f"L'{adm.lower()} peut <b>personnaliser les accès</b> de chaque employé (cocher ou décocher des pages) : voir le chapitre Utilisateurs."),
        ("warn", f"Les caissiers et {ven.lower()}s ne peuvent travailler que pendant leurs horaires planifiés. En dehors, certaines pages "
                 f"affichent « Accès restreint — Hors horaires de travail ». L'{adm.lower()} n'a aucune restriction."),
    )

    connexion = ch(
        "Connexion et premiers pas",
        ("ol", ["Ouvrez l'application dans votre navigateur (Chrome recommandé).",
                f"En haut de la page, le sélecteur <b>Pharmacie / Boutique</b> adapte l'accueil : choisissez <b>{'Pharmacie' if P else 'Boutique'}</b>.",
                "Saisissez l'adresse e-mail et le mot de passe fournis par votre administrateur, puis cliquez sur <b>Se connecter</b>.",
                f"Si la double authentification est activée pour votre compte {adm.lower()}, saisissez le code à 6 chiffres reçu par SMS.",
                "Vous arrivez sur le Tableau de bord."]),
        ("img", "login", f"Écran de connexion {app}"),
        ("h", "Double authentification (code SMS)"),
        ("ul", [f"Concerne les comptes {adm.lower()} quand elle est activée : un code est envoyé au numéro de téléphone enregistré sur le compte.",
                "Le code expire au bout de 5 minutes ; le bouton « Renvoyer le code » permet d'en recevoir un nouveau.",
                "« Se souvenir de cet appareil 30 jours » évite de redemander le code sur ce poste. À éviter sur un ordinateur partagé."]),
        ("h", "Recherche publique"),
        ("p", f"Sans se connecter, la page d'accueil permet aux clients de rechercher un {'médicament dans les pharmacies' if P else 'article dans les boutiques'} "
              "proches et de voir leurs horaires d'ouverture."),
        ("h", "Navigation"),
        ("ul", ["Sur ordinateur : menu principal dans la barre latérale gauche (réductible).",
                "Sur mobile : bouton menu (trois traits) en haut à gauche.",
                "L'indicateur de shift et l'état de synchronisation restent toujours visibles.",
                "Le bouton <b>Changer mot de passe</b> de la barre latérale permet à chacun de modifier son propre mot de passe."]),
        ("tip", "Sur téléphone ou tablette, installez l'application : menu du navigateur &gt; « Ajouter à l'écran d'accueil »."),
    )

    dashboard = ch(
        "Tableau de bord",
        ("p", f"Le tableau de bord donne une vue d'ensemble en temps réel de l'activité de {com}."),
        ("img", "dashboard", "Tableau de bord"),
        ("ul", ["<b>Ventes par mode de paiement</b> du jour (ou d'une date choisie) avec le détail des rabais et des ventes partielles",
                "<b>Trésorerie du jour</b> : encaissements réels, identiques au résumé comptable des Rapports",
                "<b>Graphique des 7 derniers jours</b>",
                "<b>Informations rapides</b> : approvisionnements en attente de validation, stock bas à surveiller"
                + (", produits en péremption" if P else ""),
                "Retours du jour"]),
        ("tip", "Cliquez sur un badge d'alerte (stock bas" + (", péremption" if P else "") + f") pour ouvrir la liste des {arts} filtrée."),
    )

    shifts = ch(
        "Gestion de la caisse (shifts)",
        ("p", f"Avant de vendre, chaque caissier ou {ven.lower()} ouvre un <b>shift</b> (session de caisse) ; à la fin de son service il le ferme en comptant la caisse."),
        ("h", "Ouvrir un shift"),
        ("ol", ["Cliquez sur l'indicateur de shift ou sur le bouton <b>Ouvrir</b> du badge « Aucun shift ».",
                "Saisissez le fonds de caisse initial (espèces présentes au démarrage).",
                "Vérifiez l'heure de fin prévue (pré-remplie depuis la planification) et confirmez."]),
        ("warn", "Un employé ne peut ouvrir un shift que s'il est planifié ce jour-là et pendant ses horaires. "
                 f"Pour {le_adm}, la fenêtre d'ouverture de caisse proposée à la connexion est facultative."),
        ("h", "Clôturer un shift"),
        ("ol", ["Comptez l'argent réellement présent dans la caisse.",
                "Cliquez sur <b>Clôturer ma caisse</b> puis <b>Clôturer le shift</b> et saisissez le montant compté.",
                "L'application compare avec le montant théorique et enregistre l'écart ; un reçu de clôture peut être imprimé."]),
        ("p", "Des alertes s'affichent 30 minutes et 5 minutes avant la fin du shift, puis à l'heure de fin. "
              f"Le « montant attendu » n'est visible que par {le_adm}, pour garantir un comptage honnête."),
        ("h", f"Historique des shifts ({adm})"),
        ("img", "shifts", "Historique des shifts"),
        ("p", "Liste de tous les shifts : employé, heures d'ouverture et de fermeture, fonds initial, ventes, montant compté et écart."),
    )

    planif = ch(
        f"Planification des shifts ({adm})",
        ("img", "shift_schedules", "Calendrier de planification"),
        ("ol", ["Menu <b>Planification Shifts</b> &gt; vue Mois ou Semaine.",
                "Cliquez sur un jour ou sur <b>Nouvelle planification</b>.",
                "Choisissez l'employé, l'heure de début, l'heure de fin et la durée maximale, ajoutez une note si besoin, puis enregistrez."]),
        ("tip", "La <b>Planification rapide</b> crée en une fois les horaires d'un employé sur plusieurs jours (par exemple toute la semaine)."),
        ("ul", ["Un employé non planifié ne peut pas ouvrir de shift ce jour-là, ni avant l'heure de début, ni après l'heure de fin.",
                "Les planifications sont modifiables et supprimables à tout moment."]),
    )

    vente_steps = ["Menu <b>Ventes</b> &gt; <b>Nouvelle vente</b>.",
                   f"Recherchez un {art} par son nom ou son code-barres (ou scannez-le avec la caméra via l'icône de scan) et cliquez dessus pour l'ajouter au panier.",
                   "Ajustez les quantités" + ("" if P else " ; pour un article vendu au poids, saisissez une quantité décimale (ex. 1,5 kg)") + ". Le total se calcule automatiquement.",
                   "Sélectionnez éventuellement un client (obligatoire pour une vente à crédit)."]
    if P:
        vente_steps.append("Pour un client assuré, sélectionnez sa carte : la part de l'assurance est calculée automatiquement (voir chapitre Clients assurés).")
    vente_steps += [f"Appliquez un rabais ou un code promo si nécessaire ({ven.lower()} et caissier : 5 % maximum, une remise par jour).",
                    "Choisissez le mode de paiement et saisissez le montant reçu.",
                    "Cliquez sur <b>Valider la vente</b> : le stock diminue et le reçu peut être imprimé."]
    ventes = ch(
        "Effectuer une vente",
        ("img", "sales", "Historique des ventes"),
        ("h", "Créer une vente"),
        ("ol", vente_steps),
        ("img", "sale_new", "Nouvelle vente avec panier"),
        ("h", "Modes de paiement"),
        ("table", [["Mode", "Fonctionnement"],
                   ["Espèces", "La monnaie à rendre est calculée automatiquement."],
                   ["Carte bancaire", "Paiement par TPE."],
                   ["Orange Money / MTN Money", "Saisir le numéro et la référence du paiement marchand."],
                   ["Chèque", "Paiement par chèque."],
                   ["Crédit (dette)", "Le client paye plus tard : un client doit être sélectionné et son plafond de crédit est vérifié."],
                   ["Paiement mixte", "Le paiement est divisé entre deux modes (ex. espèces + Orange Money, ou partiel + crédit)."]]),
        ("p", f"L'{adm.lower()} peut ajouter, désactiver ou réordonner les modes de paiement (voir chapitre Modes de paiement)."),
        ("h", "Reçu"),
        ("p", "Selon les paramètres, l'application propose d'imprimer le reçu après chaque vente, ou l'envoie directement à l'imprimante. "
              "Un reçu peut être réimprimé ou téléchargé en PDF depuis le détail de la vente."),
        ("h", "Ventes à crédit"),
        ("ul", ["Sélectionnez le client puis choisissez Crédit, ou saisissez un paiement partiel : le reste devient une dette client.",
                "Le crédit disponible du client s'affiche ; si le montant dépasse son plafond, la vente à crédit est refusée."]),
    )

    rabais = ch(
        "Rabais et codes promo",
        ("table", [["Type", "Description", "Déclenché par"],
                   ["Rabais manuel", "Pourcentage ou montant saisi sur la vente.", "Le vendeur"],
                   ["Code promo", "Code créé par l'administrateur, validé en temps réel (montant minimum, dates, nombre d'utilisations).", "Le client donne le code"],
                   ["Rabais automatique", "Règles : volume d'achat, fidélité du client" + (", produits proches de la péremption" if P else "") + ".", "Automatique"],
                   ["Rabais par " + art, "% ou montant sur une ligne du panier, avec motif.", "Le vendeur"]]),
        ("p", "Tous les rabais sont cumulables et détaillés dans le récapitulatif de la vente ; une notification s'affiche quand un rabais automatique s'applique."),
        ("h", "Limites des remises accordées par le personnel"),
        ("ul", [f"Un {ven.lower()} ou un caissier ne peut pas accorder plus de <b>5 % du prix de vente</b> (rabais manuel et rabais par {art} confondus).",
                "Il ne peut accorder qu'<b>une seule vente avec remise par jour</b> ; à la seconde, la vente est refusée tant que la remise n'est pas retirée.",
                f"Le prix d'un {art} ne peut pas être inférieur au prix enregistré : si un prix vient de changer, actualisez la page avant de refaire la vente.",
                f"{le_adm.capitalize()} n'est pas concerné par ces limites. Les codes promo et les rabais automatiques qu'il a configurés s'appliquent normalement, à leur montant prévu."]),
        ("tip", "Ces limites sont contrôlées par le serveur : elles s'appliquent aussi aux ventes saisies hors ligne, au moment de leur envoi."),
        ("img", "promo_codes", "Codes promo"),
        ("h", f"Créer un code promo ({adm})"),
        ("ol", ["Menu <b>Rabais &gt; Codes Promo</b> &gt; Nouveau code.",
                "Définissez le code, le type de remise (% ou montant) et sa valeur.",
                "Fixez les conditions : montant minimum, dates de validité, nombre maximum d'utilisations, puis enregistrez."]),
        ("img", "discount_rules", "Règles de rabais automatiques"),
        ("p", "La page <b>Règles</b> gère les rabais automatiques ; la page <b>Historique</b> liste tous les rabais accordés avec l'employé qui a réalisé la vente."),
    )

    attente = ch(
        "Ventes en attente",
        ("p", "Une vente peut être mise en pause pour être reprise plus tard (client parti chercher de l'argent, autre client pressé…)."),
        ("ol", ["Dans la nouvelle vente, remplissez le panier puis cliquez sur <b>Mettre en attente</b> : le stock n'est pas touché.",
                "Pour la reprendre : bouton <b>En attente</b> de la page Ventes &gt; <b>Reprendre</b>.",
                "Terminez la vente normalement : le stock n'est déduit qu'à la validation."]),
        ("ul", ["Les ventes en attente sont partagées entre tous les utilisateurs.", "Elles expirent après 24 heures et peuvent être supprimées."]),
    )

    retours = ch(
        "Retours de produits" if P else "Retours d'articles",
        ("p", f"Un client peut retourner un {art} dans le délai autorisé (3 jours par défaut, modifiable dans les Paramètres)."),
        ("ol", ["Dans l'historique des ventes, ouvrez la vente concernée et cliquez sur <b>Retour</b>.",
                "Sélectionnez les articles et quantités retournés et indiquez le motif (obligatoire).",
                "Validez : le stock est réintégré et le remboursement enregistré."
                + (" Pour une vente assurée, seule la part client est remboursée au client ; la part assureur est déduite de la créance." if P else "")]),
        ("p", "Les retours apparaissent sur le tableau de bord et sont déduits des rapports de ventes."),
    )

    prod_steps = [f"Menu <b>{menu_arts}</b> &gt; <b>Ajouter un {art}</b>. Si le {art} existe déjà, la recherche le propose.",
                  "Renseignez le nom, le code-barres (CIP / EAN), la catégorie et l'unité.",
                  f"Cochez si besoin : <b>Vente au poids / quantités décimales</b> (0,5 kg, 1,25 L…)"
                  + (" et <b>Non remboursable par les assurances</b>." if P else "."),
                  "Enregistrez. Les prix, le stock" + (" et les dates de péremption" if P else "") + " sont ensuite gérés par les <b>approvisionnements</b>."]
    produits = ch(
        f"Gestion des {arts}",
        ("img", "products", f"Catalogue des {arts}"),
        ("h", f"Créer un {art}"),
        ("ol", prod_steps),
        ("img", "product_form", f"Formulaire de création d'un {art}"),
        ("h", "Recherche et filtres"),
        ("ul", ["Recherche instantanée par nom, référence ou code-barres ; chargement automatique en défilant.",
                "Filtres par catégorie" + ("" if P else ", par <b>rayon</b>") + " et par statut : actifs, désactivés, stock bas"
                + (", péremption proche, périmés." if P else ".")]),
        ("h", "Catégories" + ("" if P else " et rayons")),
        ("p", "Chaque catégorie a un <b>coefficient de marge</b> (1,4 par défaut) et un stock minimum facultatif qui remplace le seuil global."
              + ("" if P else " Le champ <b>Rayon</b> regroupe les catégories par zone du magasin (Alimentaire, Droguerie, Bazar…) : il sert aux filtres et s'imprime sur les étiquettes.")),
        ("h", "Désactiver plutôt que supprimer"),
        ("p", f"Un {art} déjà vendu ne peut pas être supprimé (l'historique doit être conservé) : <b>désactivez-le</b>. Il disparaît alors de la caisse mais reste dans les rapports."),
        ("h", "Étiquettes de prix"),
        ("ol", [f"Sur la fiche d'un {art}, cliquez sur l'icône imprimante <b>Imprimer étiquette</b>.",
                "Choisissez la taille de l'étiquette et le nombre d'exemplaires.",
                "Cliquez sur <b>Imprimer</b> : chaque étiquette porte le nom, le prix, le code-barres" + ("" if P else " et le rayon") + "."]),
        ("img", "labels", "Impression d'étiquettes"),
        ("h", "Liste de réapprovisionnement"),
        ("p", f"Le bouton <b>Réappro CSV</b> prépare une commande fournisseur : ajoutez les {arts} sous le seuil (ou choisis un à un), "
              "ajustez les quantités puis exportez le fichier CSV à envoyer au fournisseur."),
    )
    if not P:
        produits["blocks"] += [
            ("h", "Importer des articles (CSV)"),
            ("ol", ["Bouton <b>Import CSV</b> de la page Articles.",
                    "Téléchargez le <b>modèle CSV</b> et remplissez-le (nom, code-barres, catégorie, rayon, unité, vente au poids…).",
                    "Sélectionnez le fichier (<b>2 Mo maximum</b>) puis lancez l'import : les articles et catégories manquantes sont créés."]),
            ("img", "shop_import", "Import CSV des articles"),
        ]

    appro = ch(
        "Approvisionnements (achats fournisseurs)",
        ("p", "Un approvisionnement enregistre une livraison fournisseur. Il suit deux étapes : <b>saisie</b> puis <b>validation</b>."),
        ("img", "supplies", "Liste des approvisionnements"),
        ("h", "Saisir un approvisionnement"),
        ("ol", ["Menu <b>Approvisionnements</b> &gt; <b>Nouvel approvisionnement</b>.",
                "Choisissez la date et le fournisseur (ou créez-le) ; bon de commande, bon de livraison et facture sont facultatifs.",
                f"Ajoutez chaque {art} livré : quantité, prix de cession HT, n° de lot, emplacement, date de péremption (future) et, si besoin, un prix public modifié.",
                "Enregistrez : l'approvisionnement est <b>En attente</b>."]),
        ("img", "supply_form", "Saisie d'un approvisionnement"),
        ("h", "Importer un approvisionnement (CSV / Excel)"),
        ("ol", ["Bouton <b>Importer CSV / Excel</b> &gt; téléchargez le modèle Excel ou CSV.",
                "Choisissez le fournisseur et le n° de facture (obligatoires), puis le fichier (<b>2 Mo maximum</b>).",
                "Vérifiez l'aperçu : les prix publics qui vont changer sont signalés. Confirmez pour créer l'approvisionnement en attente."]),
        ("img", "supply_import", "Import d'un approvisionnement"),
        ("h", f"Valider un approvisionnement ({adm} / {ven})"),
        ("ul", ["Le stock de chaque article est augmenté et les lots sont créés avec leur date de péremption.",
                "Le prix de cession est mis à jour et le prix public recalculé (ou remplacé par le prix public modifié).",
                "Une dette fournisseur est créée automatiquement pour le montant de la livraison.",
                "Un approvisionnement validé ne peut plus être modifié ; une erreur se corrige par <b>correction</b> motivée ou par un avoir."]),
        ("warn", "Tous les totaux sont calculés sur le prix de cession HT. Vérifiez les prix avant de valider : la validation change les prix de vente en caisse."),
    )

    stock = ch(
        "Gestion du stock",
        ("h", "Mouvements de stock"),
        ("img", "stock_movements", "Historique des mouvements"),
        ("p", "Chaque entrée (approvisionnement, retour, ajustement) et sortie (vente, perte) est tracée avec la date, la quantité et l'employé."),
        ("p", f"Seul {le_adm} peut ajuster le stock (correction, sortie manuelle). Les autres comptes enregistrent les entrées par un approvisionnement et les sorties par une vente ou une déclaration de perte, validée par {le_adm}."),
        ("h", "Pertes"),
        ("img", "stock_losses", "Gestion des pertes"),
        ("ol", ["Menu <b>Pertes</b> &gt; <b>Déclarer une perte</b>.",
                f"Choisissez le {art}, la quantité, le motif (casse, péremption, vol…) et une explication.",
                f"La déclaration est soumise à validation {de_adm} : une fois validée, le stock diminue ; elle peut aussi être rejetée avec un motif."]),
        ("h", f"Inventaire physique ({adm})"),
        ("img", "inventory", "Inventaire physique"),
        ("ol", ["Menu <b>Inventaire</b> &gt; <b>Nouvel inventaire</b> ; cochez des catégories pour un inventaire partiel (aucune = tout le stock).",
                "Imprimez la fiche d'inventaire, comptez puis saisissez le stock réel de chaque article.",
                "L'application calcule les excédents, manques et leur valeur ; les ventes faites pendant le comptage sont signalées.",
                "Cliquez sur <b>Ajuster les stocks</b> pour appliquer les quantités comptées. L'historique des inventaires reste consultable."]),
        ("h", f"Gestion des prix ({adm})"),
        ("img", "price_management", "Gestion des prix par lot"),
        ("p", "La page <b>Gestion des Prix</b> liste les lots en stock par approvisionnement et permet de modifier leur prix de cession ou leur prix public ; "
              "chaque modification est tracée (auteur et date)."),
    )

    clients = ch(
        "Clients et dettes clients",
        ("img", "customers", "Fiches clients"),
        ("h", "Créer un client"),
        ("ol", ["Menu <b>Clients</b> &gt; <b>Ajouter un client</b>.",
                "Renseignez le nom, le téléphone et le <b>plafond de crédit</b> (0 = pas de vente à crédit).",
                "Enregistrez. Un client endetté peut être désactivé : sa dette reste active mais aucune nouvelle vente ne lui est possible."]),
        ("h", f"Dettes clients ({adm})"),
        ("img", "debts", "Tableau de bord des dettes"),
        ("ul", ["Vue d'ensemble : total des créances, clients endettés, dettes en retard, remboursements reçus, top clients endettés.",
                "<b>Encaisser</b> un remboursement partiel ou total avec le mode de paiement (un shift doit être ouvert).",
                "<b>Abandonner</b> une dette irrécouvrable avec justification : le plafond de crédit du client passe à zéro.",
                "Une dette sans échéance est marquée <b>En retard</b> après 90 jours (modifiable dans les Paramètres)."]),
    )

    assures = ch(
        "Clients assurés et soldes assureurs",
        ("p", "DynPharma gère la prise en charge des ventes par les sociétés d'assurance et les entreprises."),
        ("img", "insurance", "Clients assurés"),
        ("h", "Enregistrer un assuré"),
        ("ol", ["Menu <b>Clients assurés</b> : créez d'abord la société d'assurance et, si besoin, l'entreprise de l'assuré.",
                "<b>Nouvelle carte d'assuré</b> : client, assureur, n° de carte, taux de prise en charge, plafond (par mois ou sans période) et dates de validité.",
                "Ajoutez les ayants droit (conjoint, enfants) qui bénéficient de la même carte."]),
        ("h", "Vendre à un assuré"),
        ("ul", ["Dans la nouvelle vente, sélectionnez le client assuré et le bénéficiaire : l'application affiche la base remboursable, la part assurance et le <b>reste à payer par le client</b>.",
                "Les produits marqués « Non remboursables » restent 100 % à la charge du client.",
                "Le plafond restant est vérifié ; une carte inactive ou expirée donne une vente sans prise en charge."]),
        ("h", f"Soldes assureurs ({adm})"),
        ("img", "insurance_claims", "Soldes assureurs"),
        ("ol", ["Chaque vente assurée crée une <b>créance</b> sur l'assureur (onglet Créances). Une créance rejetée par l'assureur devient une dette du client.",
                "<b>Nouveau bordereau</b> : regroupe les créances en attente d'un assureur sur une période ; téléchargez le PDF à lui envoyer.",
                "<b>Enregistrer un règlement</b> à réception du paiement de l'assureur.",
                "Les retours sur ventes déjà réglées créent des <b>avoirs dus aux assureurs</b>, déduits du prochain bordereau ou remboursables directement."]),
    )

    fournisseurs = ch(
        "Fournisseurs et solde fournisseurs",
        ("img", "suppliers", "Répertoire des fournisseurs"),
        ("p", "Le menu <b>Fournisseurs</b> gère le répertoire (nom, contact, adresse). Le menu <b>Solde Fournisseurs</b> gère ce que vous devez — ou ce que le fournisseur vous doit."),
        ("img", "supplier_debts", "Solde fournisseurs"),
        ("ul", ["Une dette fournisseur est créée à chaque validation d'approvisionnement.",
                "<b>Enregistrer un paiement</b> partiel ou total (espèces, virement, chèque). Les dettes de plus de 3 mois sont marquées En retard.",
                "<b>Avoir</b> : somme que le fournisseur vous doit (livraison incomplète, produits endommagés) ; il vient en déduction du solde.",
                "<b>Abandon</b> d'une dette avec justification."]),
    )

    rapports = ch(
        "Rapports et statistiques",
        ("img", "reports", "Page des rapports"),
        ("ul", ["<b>Résumé comptable</b> (" + adm + ") sur une période : chiffre d'affaires brut, rabais par source, retours, CA net encaissé, "
                "casses valorisées, avoirs et dettes fournisseurs" + (", suivi des créances assurances" if P else "") + ".",
                "Ventes par période et par mode de paiement, ventes à crédit et partielles.",
                "Valorisation du stock au prix d'achat, top " + arts + " et évolution des ventes."]),
        ("tip", "Le résumé comptable justifie chaque écart : rabais, retours et casses sont tous tracés, rien n'apparaît comme perte inexpliquée."),
    )

    users = ch(
        f"Utilisateurs ({adm})",
        ("img", "users", "Gestion des utilisateurs"),
        ("ol", ["Menu <b>Utilisateurs</b> &gt; <b>Ajouter un utilisateur</b>.",
                f"Renseignez prénom, nom, e-mail, code employé (ex. CAI-002), téléphone (utilisé pour le code SMS des {adm.lower()}s) et mot de passe (6 caractères minimum).",
                f"Choisissez le rôle ({adm}, {ven} ou Caissier).",
                "Étape <b>Configuration Accès</b> : les pages autorisées sont pré-cochées selon le rôle ; cochez ou décochez pour personnaliser (boutons « Défauts du rôle » et « Tout cocher »).",
                "Enregistrez : l'utilisateur peut se connecter immédiatement."]),
        ("img", "user_form", "Création d'un utilisateur"),
        ("ul", ["Bouton <b>Réinitialiser le mot de passe</b> pour un employé qui a oublié le sien : ses sessions ouvertes avec l'ancien mot de passe sont fermées aussitôt.",
                "Un utilisateur peut être désactivé sans être supprimé : il est déconnecté <b>immédiatement</b>, même s'il était en train de travailler.",
                "Un changement de rôle s'applique tout de suite aux droits de l'employé ; les pages du menu se mettent à jour à sa prochaine connexion.",
                "Le bouton <b>Déconnexion</b> ferme réellement la session sur le serveur."]),
    )

    paiements = ch(
        f"Modes de paiement ({adm})",
        ("img", "payment_methods", "Modes de paiement"),
        ("ul", ["Activez ou désactivez les modes proposés en caisse et définissez leur ordre d'affichage.",
                "<b>Nouveau mode</b> : nom, identifiant (non modifiable ensuite) et champs à saisir lors du paiement (numéro, référence…) avec un aperçu."]),
    )

    params_rows = [["Paramètre", "Rôle"],
                   [f"Nom, adresse, téléphone de {com}", "Imprimés sur les reçus et documents."],
                   ["Logo et message du reçu", "Logo en haut du ticket et message de pied de page."],
                   ["Impression du reçu", "Proposer l'impression après chaque vente ou l'envoyer directement à l'imprimante."],
                   ["Devise", "GNF par défaut (FCFA, €, $ disponibles)."],
                   ["Seuil de stock bas / stock minimum", "Déclenchent les alertes de stock."],
                   ["Délai de retour", "3 jours par défaut."]]
    if P:
        params_rows.append(["Alerte péremption", "30 jours par défaut."])
    params_rows += [["Dettes", "Délai avant retard (90 jours) et nombre de clients du « Top Clients Endettés »."],
                    ["Shifts", "Durée par défaut et fuseau horaire (Africa/Conakry)."],
                    ["Fiche publique", "Horaires d'ouverture" + (" et pharmacie de garde (ouverte 24h/24)" if P else "") + " affichés dans la recherche publique."],
                    ["Valorisation du stock", "FEFO (premier périmé, premier sorti), FIFO, LIFO ou coût moyen pondéré."]]
    params = ch(
        f"Paramètres ({adm})",
        ("img", "settings", "Page des paramètres, rangée en onglets"),
        ("p", "La page Paramètres est rangée en onglets ; l'onglet ouvert est affiché en couleur."),
        ("ul", ["<b>Informations générales et horaires</b> : coordonnées, logo, reçu, devise, seuils de stock et fiche publique.",
                "<b>Mode Hors Ligne (PWA)</b> : préchargement et synchronisation des données de l'appareil.",
                "<b>Autres</b> : retours, " + ("péremption, " if P else "") + "dettes, shifts et valorisation du stock.",
                "<b>Serveur local</b> : visible uniquement quand l'application est installée sur un serveur dans vos locaux (sauvegardes, synchronisation vers le cloud, commerce relié)."]),
        ("table", params_rows),
        ("p", "Le bouton de téléchargement de ce manuel se trouve en haut de la page Paramètres."),
    )

    offline = ch(
        "Mode hors-ligne",
        ("ul", [f"{app} continue de fonctionner en cas de coupure internet : {arts}, clients et ventes récentes sont gardés sur l'appareil.",
                "Les opérations faites hors-ligne sont mises en file d'attente puis synchronisées automatiquement au retour de la connexion (et toutes les 15 minutes).",
                "Dans Paramètres, onglet <b>Mode Hors Ligne (PWA)</b> : <b>Précharger les données</b> en début de journée, <b>Synchroniser maintenant</b>, ou <b>Synchronisation complète</b> pour tout re-télécharger."]),
        ("warn", "Ne fermez pas le navigateur tant que des modifications sont en attente de synchronisation."),
    )

    faq_items = [
        ("Je ne peux pas ouvrir mon shift, le bouton est grisé.", f"Vous n'êtes pas planifié aujourd'hui ou vous êtes hors de vos horaires : demandez à {le_adm} de vous planifier."),
        (f"Le prix de vente d'un {art} n'a pas changé après une livraison.", "Vérifiez que l'approvisionnement a été validé : c'est la validation qui met à jour le stock et les prix."),
        ("Une vente à crédit est refusée.", "Le client a atteint son plafond de crédit : vérifiez sa fiche ou encaissez d'abord un remboursement."),
        (f"Je ne peux pas supprimer un {art}.", f"Il a déjà été vendu : désactivez-le à la place, l'historique est ainsi conservé."),
        ("Comment corriger une erreur de vente ?", "Faites un retour depuis l'historique des ventes (dans le délai autorisé) puis refaites la vente."),
        ("Je ne reçois pas le code SMS de connexion.", "Le code expire après 5 minutes ; utilisez « Renvoyer le code » et vérifiez le numéro de téléphone de votre compte auprès de l'administrateur."),
        ("L'application affiche « Hors ligne ».", "Continuez à travailler : les opérations seront synchronisées au retour de la connexion."),
        ("Un employé ne voit pas une page.", f"Son rôle ou ses accès personnalisés ne l'incluent pas : {le_adm} les modifie dans Utilisateurs, puis l'employé se reconnecte."),
    ]
    if not P:
        faq_items.insert(2, ("Je ne peux pas saisir 1,5 kg dans le panier.", "Cochez « Vente au poids / quantités décimales » sur la fiche de l'article."))
    faq = ch("Questions fréquentes", *[b for q, r in faq_items for b in (("h", q), ("p", r))])

    gloss = [["Terme", "Définition"],
             ["Prix de cession (HT)", "Prix d'achat auprès du fournisseur, hors taxes."],
             ["Prix public", "Prix de vente = Prix de cession × Coefficient de marge."],
             ["Coefficient de marge", "Multiplicateur défini par catégorie (1,4 par défaut)."],
             ["Shift", "Session de caisse d'un employé, de l'ouverture à la fermeture avec comptage."],
             ["Écart de caisse", "Différence entre le montant théorique et le montant compté."],
             ["FEFO", "Premier périmé, premier sorti : les lots qui périment en premier sortent en premier."],
             ["Avoir fournisseur", "Somme due par un fournisseur (livraison incomplète, produits endommagés)."],
             ["Dette client", "Montant restant dû après une vente à crédit ou partielle."],
             ["Vente en attente", "Vente en pause, sans impact sur le stock, expire après 24 h."]]
    if P:
        gloss += [["Bordereau", "Relevé des créances envoyé à un assureur pour paiement."],
                  ["Ayant droit", "Personne couverte par la carte d'un assuré (conjoint, enfant)."]]
    else:
        gloss += [["Rayon", "Zone du magasin regroupant plusieurs catégories (Alimentaire, Droguerie…)."],
                  ["Vente au poids", "Article vendu en quantité décimale (kg, litre…)."]]
    gloss.append(["PWA", "Application web installable qui fonctionne hors-ligne."])
    glossaire = ch("Glossaire", ("table", gloss))

    order = [presentation, roles, connexion, dashboard, shifts, planif, ventes, rabais, attente, retours, produits,
             appro, stock, clients]
    if P:
        order.append(assures)
    order += [fournisseurs, rapports, users, paiements, params, offline, faq, glossaire]
    return order
