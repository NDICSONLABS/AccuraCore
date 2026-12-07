from __future__ import annotations

from accura.modules.reporting.domain.statements import (
    SYCEBUNOL_VERSION,
    AccountPattern,
    BalanceDirection,
    FormulaOp,
    LineFormula,
    LineKind,
    StatementDefinition,
    StatementKind,
    StatementLine,
    StatementSide,
)
from accura.shared_kernel.ids import generate_uuid


def compte_resultat_definition() -> StatementDefinition:
    """SYCEBUNOL Compte de résultat, Section 6, p.345.

    R-1: XA includes RH. Charges are positive magnitudes so XC = XA - XB.
    """
    lines: list[StatementLine] = []
    position = 0

    def detail(ref: str, label: str, prefixes: tuple[str, ...]) -> None:
        nonlocal position
        position += 1
        lines.append(
            StatementLine(
                ref=ref,
                label=label,
                kind=LineKind.DETAIL,
                position=position,
                patterns=tuple(AccountPattern(prefix=p) for p in prefixes),
            )
        )

    def total(ref: str, label: str, op: FormulaOp, refs: tuple[str, ...]) -> None:
        nonlocal position
        position += 1
        lines.append(
            StatementLine(
                ref=ref,
                label=label,
                kind=LineKind.TOTAL,
                position=position,
                formula=LineFormula(op=op, refs=refs),
            )
        )

    detail("RA", "Cotisations", ("701",))
    detail(
        "RB",
        "Dotations consomptibles transférées au compte de résultat",
        ("703",),
    )
    detail("RC", "Revenus liés à la générosité", ("704",))
    detail("RD", "Ventes de marchandises", ("7051",))
    detail("RE", "Ventes de services et produits finis", ("7052", "7053"))
    detail("RF", "Subventions d'exploitation", ("71",))
    detail(
        "RG",
        "Autres produits et transferts de charges",
        ("706", "707", "708", "72", "73", "75", "77", "78"),
    )
    detail(
        "RH",
        "Reprises de provisions, dépréciations, subventions et autres reprises",
        ("79",),
    )
    total(
        "XA",
        "REVENUS DES ACTIVITES ORDINAIRES",
        FormulaOp.SUM,
        ("RA", "RB", "RC", "RD", "RE", "RF", "RG", "RH"),
    )

    detail("TA", "Achats de biens et services liés à l'activité", ("601",))
    detail(
        "TB",
        "Variation de stocks des achats de biens et services liés à l'activité",
        ("6031",),
    )
    detail("TC", "Achats de marchandises et matières premières", ("602",))
    detail("TD", "Autres achats", ("604", "605", "606", "608"))
    detail(
        "TE",
        "Variation de stocks de marchandises, de matières premières et autres",
        ("6032", "6033", "6034", "6035"),
    )
    detail("TF", "Transports", ("61",))
    detail("TG", "Services extérieurs", ("62", "63"))
    detail("TH", "Impôts et taxes", ("64",))
    detail("TI", "Autres charges", ("65",))
    detail("TJ", "Charges de personnel", ("66",))
    detail("TK", "Frais financiers et charges assimilées", ("67",))
    detail(
        "TL",
        "Dotations aux amortissements, aux provisions, aux dépréciations et autres",
        ("68", "69"),
    )
    total(
        "XB",
        "CHARGES DES ACTIVITES ORDINAIRES",
        FormulaOp.SUM,
        ("TA", "TB", "TC", "TD", "TE", "TF", "TG", "TH", "TI", "TJ", "TK", "TL"),
    )
    total("XC", "RESULTAT DES ACTIVITES ORDINAIRES", FormulaOp.DIFF, ("XA", "XB"))

    detail("TM", "Produits H.A.O.", ("82", "84", "86", "88"))
    detail("TN", "Charges H.A.O.", ("81", "83", "85", "87"))
    total("XD", "RESULTAT H.A.O.", FormulaOp.DIFF, ("TM", "TN"))
    total("XE", "RESULTAT NET", FormulaOp.SUM, ("XC", "XD"))

    return StatementDefinition(
        id=generate_uuid(),
        kind=StatementKind.COMPTE_RESULTAT,
        version=SYCEBUNOL_VERSION,
        label="SYCEBUNOL Compte de résultat",
        lines=tuple(lines),
    )


def _p(
    prefix: str,
    direction: BalanceDirection = BalanceDirection.ANY,
    excludes: tuple[str, ...] = (),
) -> AccountPattern:
    return AccountPattern(prefix=prefix, excludes=excludes, direction=direction)


def bilan_definition() -> StatementDefinition:
    """SYCEBUNOL Bilan, Section 6 p.344, with R-2, R-3 and R-5 applied.

    Headings AA/AD/AH/AO carry no accounts (R-3). DW takes credit balances of
    52/53 (R-2). In-progress impairments 2919/2939/2949 route by the category
    digit of the entity's six-digit code (R-5); 2951/2952 are the advances
    impairments and stay on AG/AN.
    """
    lines: list[StatementLine] = []
    position = 0
    actif = StatementSide.ACTIF
    passif = StatementSide.PASSIF
    debit = BalanceDirection.DEBIT
    credit = BalanceDirection.CREDIT

    def detail(
        ref: str,
        label: str,
        side: StatementSide,
        patterns: tuple[AccountPattern, ...],
    ) -> None:
        nonlocal position
        position += 1
        lines.append(
            StatementLine(
                ref=ref,
                label=label,
                kind=LineKind.DETAIL,
                position=position,
                side=side,
                patterns=patterns,
            )
        )

    def group(
        ref: str,
        label: str,
        side: StatementSide,
        refs: tuple[str, ...],
        kind: LineKind = LineKind.TOTAL,
    ) -> None:
        nonlocal position
        position += 1
        lines.append(
            StatementLine(
                ref=ref,
                label=label,
                kind=kind,
                position=position,
                side=side,
                formula=LineFormula(op=FormulaOp.SUM, refs=refs),
            )
        )

    group(
        "AA",
        "IMMOBILISATIONS NON RECUES ET USUFRUIT TEMPORAIRE",
        actif,
        ("AB", "AC"),
        LineKind.HEADING,
    )
    detail("AB", "Immobilisations incorporelles", actif, (_p("201"), _p("280"), _p("2901")))
    detail(
        "AC",
        "Immobilisations corporelles et financières",
        actif,
        (_p("202"), _p("203"), _p("204"), _p("205"), _p("2902")),
    )

    group("AD", "IMMOBILISATIONS INCORPORELLES", actif, ("AE", "AF", "AG"), LineKind.HEADING)
    detail(
        "AE",
        "Brevets, licences, logiciels et droits similaires",
        actif,
        (
            _p("212"),
            _p("213"),
            _p("214"),
            _p("2193"),
            _p("2812"),
            _p("2813"),
            _p("2814"),
            _p("2912"),
            _p("2913"),
            _p("2914"),
            _p("29193"),
        ),
    )
    detail(
        "AF",
        "Autres immobilisations incorporelles",
        actif,
        (_p("218"), _p("2198"), _p("2818"), _p("2918"), _p("29198")),
    )
    detail(
        "AG",
        "Avances et acomptes sur immobilisations incorporelles",
        actif,
        (_p("251"), _p("2951")),
    )

    group(
        "AH",
        "IMMOBILISATIONS CORPORELLES",
        actif,
        ("AI", "AJ", "AK", "AL", "AM", "AN"),
        LineKind.HEADING,
    )
    detail("AI", "Terrains", actif, (_p("22"), _p("282"), _p("292")))
    detail(
        "AJ",
        "Bâtiments",
        actif,
        (
            _p("231"),
            _p("232"),
            _p("233"),
            _p("2391"),
            _p("2392"),
            _p("2393"),
            _p("2396"),
            _p("2831"),
            _p("2832"),
            _p("2833"),
            _p("2931"),
            _p("2932"),
            _p("2933"),
            _p("29391"),
            _p("29392"),
            _p("29393"),
            _p("29396"),
        ),
    )
    detail(
        "AK",
        "Aménagements, agencements et installations",
        actif,
        (
            _p("234"),
            _p("235"),
            _p("238"),
            _p("2394"),
            _p("2395"),
            _p("2398"),
            _p("2834"),
            _p("2835"),
            _p("2838"),
            _p("2934"),
            _p("2935"),
            _p("2938"),
            _p("29394"),
            _p("29395"),
            _p("29398"),
        ),
    )
    detail(
        "AL",
        "Matériel, mobilier et actifs biologiques",
        actif,
        (
            _p("24", excludes=("245", "2495")),
            _p("284", excludes=("2845",)),
            _p("294", excludes=("2945", "2949")),
            _p("29491"),
            _p("29492"),
            _p("29493"),
            _p("29494"),
            _p("29496"),
            _p("29497"),
            _p("29498"),
        ),
    )
    detail(
        "AM",
        "Matériel de transport",
        actif,
        (_p("245"), _p("2495"), _p("2845"), _p("2945"), _p("29495")),
    )
    detail(
        "AN", "Avances et acomptes sur immobilisations corporelles", actif, (_p("252"), _p("2952"))
    )

    group("AO", "IMMOBILISATIONS FINANCIERES", actif, ("AX", "AY"), LineKind.HEADING)
    detail("AX", "Titres de participation", actif, (_p("26"), _p("296")))
    detail("AY", "Autres immobilisations financières", actif, (_p("27"), _p("297")))
    group("AZ", "TOTAL ACTIF IMMOBILISE", actif, ("AA", "AD", "AH", "AO"))

    detail("BA", "Actif circulant HAO", actif, (_p("485"), _p("4865"), _p("498")))
    detail(
        "BB",
        "Stocks et encours",
        actif,
        (_p("31"), _p("32"), _p("33"), _p("34"), _p("36"), _p("38"), _p("39")),
    )
    detail("BC", "Fournisseurs débiteurs", actif, (_p("409", debit), _p("490")))
    detail("BD", "Adhérents, clients-usagers", actif, (_p("41", debit, ("419",)), _p("491")))
    detail(
        "BE",
        "Autres créances",
        actif,
        (
            _p("42", debit),
            _p("43", debit),
            _p("44", debit),
            _p("45", debit),
            _p("47", debit, ("478",)),
            _p("492"),
            _p("493"),
            _p("494"),
            _p("497"),
        ),
    )
    group("BT", "TOTAL ACTIF CIRCULANT", actif, ("BA", "BB", "BC", "BD", "BE"))

    detail("BU", "Titres de placement", actif, (_p("50"), _p("590")))
    detail("BV", "Valeurs à encaisser", actif, (_p("51"), _p("591")))
    detail(
        "BW",
        "Banques, établissements financiers, caisses et assimilés",
        actif,
        (
            _p("52", debit),
            _p("53", debit),
            _p("55", debit),
            _p("57", debit),
            _p("592"),
            _p("593"),
            _p("595"),
        ),
    )
    group("BX", "TOTAL TRESORERIE ACTIF", actif, ("BU", "BV", "BW"))
    detail("BY", "Ecart de conversion-Actif", actif, (_p("478"),))
    group("BZ", "TOTAL GENERAL ACTIF", actif, ("AZ", "BT", "BX", "BY"))

    detail("CA", "Dotation non consomptible sans droit reprise", passif, (_p("101"),))
    detail("CB", "Dotation non consomptible avec droit reprise", passif, (_p("102"),))
    detail("CC", "Droit d'entrée", passif, (_p("103"),))
    detail("CD", "Dotation consomptible", passif, (_p("104"),))
    detail("CE", "Écarts de réévaluation", passif, (_p("106"),))
    detail("CF", "Report à nouveau", passif, (_p("12"),))
    detail("CG", "Réserves", passif, (_p("11"),))
    detail("CH", "Résultat net de l'exercice", passif, (_p("13"),))
    detail("CI", "Subventions d'investissement", passif, (_p("14"),))
    detail("CJ", "Provisions réglementées", passif, (_p("15"),))
    group(
        "CK",
        "TOTAL FONDS PROPRES ET ASSIMILES",
        passif,
        ("CA", "CB", "CC", "CD", "CE", "CF", "CG", "CH", "CI", "CJ"),
    )
    detail("CW", "Fonds affectés et provenant de dons et legs", passif, (_p("16"),))
    detail("CX", "Fonds reportés", passif, (_p("17"),))
    group("CY", "TOTAL FONDS AFFECTES ET REPORTES", passif, ("CW", "CX"))
    group("CZ", "TOTAL RESSOURCES PROPRES ET ASSIMILEES", passif, ("CK", "CY"))

    detail(
        "DA",
        "Emprunts et dettes financières",
        passif,
        (_p("181"), _p("182"), _p("183"), _p("185"), _p("186"), _p("188")),
    )
    detail("DB", "Dettes de location-acquisition", passif, (_p("187"),))
    detail("DC", "Provisions pour risques et charges", passif, (_p("19"),))
    group("DD", "TOTAL DETTES FINANCIERES ET RESSOURCES ASSIMILEES", passif, ("DA", "DB", "DC"))
    group("DE", "TOTAL RESSOURCES STABLES", passif, ("CZ", "DD"))

    detail(
        "DF",
        "Dettes circulantes HAO",
        passif,
        (_p("481"), _p("484"), _p("4861"), _p("488"), _p("4998")),
    )
    detail("DG", "Adhérents, clients-usagers créditeurs", passif, (_p("419", credit),))
    detail("DH", "Fournisseurs", passif, (_p("40", credit, ("409",)),))
    detail(
        "DI",
        "Autres dettes",
        passif,
        (
            _p("42", credit),
            _p("43", credit),
            _p("44", credit),
            _p("45", credit),
            _p("47", credit, ("479",)),
            _p("499", credit, ("4998",)),
            _p("599"),
        ),
    )
    group("DV", "TOTAL PASSIF CIRCULANT", passif, ("DF", "DG", "DH", "DI"))
    detail(
        "DW",
        "Banques, établissements financiers et crédits de trésorerie",
        passif,
        (_p("56"), _p("52", credit), _p("53", credit)),
    )
    group("DX", "TOTAL TRESORERIE PASSIF", passif, ("DW",))
    detail("DY", "Ecart de conversion-Passif", passif, (_p("479"),))
    group("DZ", "TOTAL GENERAL PASSIF", passif, ("DE", "DV", "DX", "DY"))

    return StatementDefinition(
        id=generate_uuid(),
        kind=StatementKind.BILAN,
        version=SYCEBUNOL_VERSION,
        label="SYCEBUNOL Bilan",
        lines=tuple(lines),
    )


# def bilan_definition() -> StatementDefinition:
#     """SYCEBUNOL Bilan, Section 6 p.344, with R-2, R-3 and R-5 applied.
#
#     Headings AA/AD/AH/AO carry no accounts (R-3). Advances impairments route to
#     AG/AN (R-5). DW takes credit balances of 52/53 (R-2).
#     """
#     lines: list[StatementLine] = []
#     position = 0
#     actif = StatementSide.ACTIF
#     passif = StatementSide.PASSIF
#     debit = BalanceDirection.DEBIT
#     credit = BalanceDirection.CREDIT
#
#     def detail(
#         ref: str,
#         label: str,
#         side: StatementSide,
#         patterns: tuple[AccountPattern, ...],
#     ) -> None:
#         nonlocal position
#         position += 1
#         lines.append(
#             StatementLine(
#                 ref=ref,
#                 label=label,
#                 kind=LineKind.DETAIL,
#                 position=position,
#                 side=side,
#                 patterns=patterns,
#             )
#         )
#
#     def group(
#         ref: str,
#         label: str,
#         side: StatementSide,
#         refs: tuple[str, ...],
#         kind: LineKind = LineKind.TOTAL,
#     ) -> None:
#         nonlocal position
#         position += 1
#         lines.append(
#             StatementLine(
#                 ref=ref,
#                 label=label,
#                 kind=kind,
#                 position=position,
#                 side=side,
#                 formula=LineFormula(op=FormulaOp.SUM, refs=refs),
#             )
#         )
#
#     group(
#         "AA",
#         "IMMOBILISATIONS NON RECUES ET USUFRUIT TEMPORAIRE",
#         actif,
#         ("AB", "AC"),
#         LineKind.HEADING,
#     )
#     detail("AB", "Immobilisations incorporelles", actif, (_p("201"), _p("280"), _p("2901")))
#     detail(
#         "AC",
#         "Immobilisations corporelles et financières",
#         actif,
#         (_p("202"), _p("203"), _p("204"), _p("205"), _p("2902")),
#     )
#
#     group("AD", "IMMOBILISATIONS INCORPORELLES", actif, ("AE", "AF", "AG"), LineKind.HEADING)
#     detail(
#         "AE",
#         "Brevets, licences, logiciels et droits similaires",
#         actif,
#         (
#             _p("212"),
#             _p("213"),
#             _p("214"),
#             _p("2193"),
#             _p("2812"),
#             _p("2813"),
#             _p("2814"),
#             _p("2912"),
#             _p("2913"),
#             _p("2914"),
#         ),
#     )
#     detail(
#         "AF",
#         "Autres immobilisations incorporelles",
#         actif,
#         (_p("218"), _p("2198"), _p("2818"), _p("2918")),
#     )
#     detail(
#         "AG",
#         "Avances et acomptes sur immobilisations incorporelles",
#         actif,
#         (_p("251"), _p("2951"), _p("2919")),
#     )
#
#     group(
#         "AH",
#         "IMMOBILISATIONS CORPORELLES",
#         actif,
#         ("AI", "AJ", "AK", "AL", "AM", "AN"),
#         LineKind.HEADING,
#     )
#     detail("AI", "Terrains", actif, (_p("22"), _p("282"), _p("292")))
#     detail(
#         "AJ",
#         "Bâtiments",
#         actif,
#         (
#             _p("231"),
#             _p("232"),
#             _p("233"),
#             _p("2391"),
#             _p("2392"),
#             _p("2393"),
#             _p("2396"),
#             _p("2831"),
#             _p("2832"),
#             _p("2833"),
#             _p("2931"),
#             _p("2932"),
#             _p("2933"),
#         ),
#     )
#     detail(
#         "AK",
#         "Aménagements, agencements et installations",
#         actif,
#         (
#             _p("234"),
#             _p("235"),
#             _p("238"),
#             _p("2394"),
#             _p("2395"),
#             _p("2398"),
#             _p("2834"),
#             _p("2835"),
#             _p("2838"),
#             _p("2934"),
#             _p("2935"),
#             _p("2938"),
#         ),
#     )
#     detail(
#         "AL",
#         "Matériel, mobilier et actifs biologiques",
#         actif,
#         (
#             _p("24", excludes=("245", "2495")),
#             _p("284", excludes=("2845",)),
#             _p("294", excludes=("2945", "2949")),
#         ),
#     )
#     detail("AM", "Matériel de transport", actif, (_p("245"), _p("2495"), _p("2845"), _p("2945")))
#     detail(
#         "AN",
#         "Avances et acomptes sur immobilisations corporelles",
#         actif,
#         (_p("252"), _p("2952"), _p("2939"), _p("2949")),
#     )
#
#     group("AO", "IMMOBILISATIONS FINANCIERES", actif, ("AX", "AY"), LineKind.HEADING)
#     detail("AX", "Titres de participation", actif, (_p("26"), _p("296")))
#     detail("AY", "Autres immobilisations financières", actif, (_p("27"), _p("297")))
#     group("AZ", "TOTAL ACTIF IMMOBILISE", actif, ("AA", "AD", "AH", "AO"))
#
#     detail("BA", "Actif circulant HAO", actif, (_p("485"), _p("4865"), _p("498")))
#     detail(
#         "BB",
#         "Stocks et encours",
#         actif,
#         (_p("31"), _p("32"), _p("33"), _p("34"), _p("36"), _p("38"), _p("39")),
#     )
#     detail("BC", "Fournisseurs débiteurs", actif, (_p("409", debit), _p("490")))
#     detail("BD", "Adhérents, clients-usagers", actif, (_p("41", debit, ("419",)), _p("491")))
#     detail(
#         "BE",
#         "Autres créances",
#         actif,
#         (
#             _p("42", debit),
#             _p("43", debit),
#             _p("44", debit),
#             _p("45", debit),
#             _p("47", debit, ("478",)),
#             _p("492"),
#             _p("493"),
#             _p("494"),
#             _p("497"),
#         ),
#     )
#     group("BT", "TOTAL ACTIF CIRCULANT", actif, ("BA", "BB", "BC", "BD", "BE"))
#
#     detail("BU", "Titres de placement", actif, (_p("50"), _p("590")))
#     detail("BV", "Valeurs à encaisser", actif, (_p("51"), _p("591")))
#     detail(
#         "BW",
#         "Banques, établissements financiers, caisses et assimilés",
#         actif,
#         (
#             _p("52", debit),
#             _p("53", debit),
#             _p("55", debit),
#             _p("57", debit),
#             _p("592"),
#             _p("593"),
#             _p("595"),
#         ),
#     )
#     group("BX", "TOTAL TRESORERIE ACTIF", actif, ("BU", "BV", "BW"))
#     detail("BY", "Ecart de conversion-Actif", actif, (_p("478"),))
#     group("BZ", "TOTAL GENERAL ACTIF", actif, ("AZ", "BT", "BX", "BY"))
#
#     detail("CA", "Dotation non consomptible sans droit reprise", passif, (_p("101"),))
#     detail("CB", "Dotation non consomptible avec droit reprise", passif, (_p("102"),))
#     detail("CC", "Droit d'entrée", passif, (_p("103"),))
#     detail("CD", "Dotation consomptible", passif, (_p("104"),))
#     detail("CE", "Écarts de réévaluation", passif, (_p("106"),))
#     detail("CF", "Report à nouveau", passif, (_p("12"),))
#     detail("CG", "Réserves", passif, (_p("11"),))
#     detail("CH", "Résultat net de l'exercice", passif, (_p("13"),))
#     detail("CI", "Subventions d'investissement", passif, (_p("14"),))
#     detail("CJ", "Provisions réglementées", passif, (_p("15"),))
#     group(
#         "CK",
#         "TOTAL FONDS PROPRES ET ASSIMILES",
#         passif,
#         ("CA", "CB", "CC", "CD", "CE", "CF", "CG", "CH", "CI", "CJ"),
#     )
#     detail("CW", "Fonds affectés et provenant de dons et legs", passif, (_p("16"),))
#     detail("CX", "Fonds reportés", passif, (_p("17"),))
#     group("CY", "TOTAL FONDS AFFECTES ET REPORTES", passif, ("CW", "CX"))
#     group("CZ", "TOTAL RESSOURCES PROPRES ET ASSIMILEES", passif, ("CK", "CY"))
#
#     detail(
#         "DA",
#         "Emprunts et dettes financières",
#         passif,
#         (_p("181"), _p("182"), _p("183"), _p("185"), _p("186"), _p("188")),
#     )
#     detail("DB", "Dettes de location-acquisition", passif, (_p("187"),))
#     detail("DC", "Provisions pour risques et charges", passif, (_p("19"),))
#     group("DD", "TOTAL DETTES FINANCIERES ET RESSOURCES ASSIMILEES", passif, ("DA", "DB", "DC"))
#     group("DE", "TOTAL RESSOURCES STABLES", passif, ("CZ", "DD"))
#
#     detail(
#         "DF",
#         "Dettes circulantes HAO",
#         passif,
#         (_p("481"), _p("484"), _p("4861"), _p("488"), _p("4998")),
#     )
#     detail("DG", "Adhérents, clients-usagers créditeurs", passif, (_p("419", credit),))
#     detail("DH", "Fournisseurs", passif, (_p("40", credit, ("409",)),))
#     detail(
#         "DI",
#         "Autres dettes",
#         passif,
#         (
#             _p("42", credit),
#             _p("43", credit),
#             _p("44", credit),
#             _p("45", credit),
#             _p("47", credit, ("479",)),
#             _p("499", credit, ("4998",)),
#             _p("599"),
#         ),
#     )
#     group("DV", "TOTAL PASSIF CIRCULANT", passif, ("DF", "DG", "DH", "DI"))
#     detail(
#         "DW",
#         "Banques, établissements financiers et crédits de trésorerie",
#         passif,
#         (_p("56"), _p("52", credit), _p("53", credit)),
#     )
#     group("DX", "TOTAL TRESORERIE PASSIF", passif, ("DW",))
#     detail("DY", "Ecart de conversion-Passif", passif, (_p("479"),))
#     group("DZ", "TOTAL GENERAL PASSIF", passif, ("DE", "DV", "DX", "DY"))
#
#     return StatementDefinition(
#         id=generate_uuid(),
#         kind=StatementKind.BILAN,
#         version=SYCEBUNOL_VERSION,
#         label="SYCEBUNOL Bilan",
#         lines=tuple(lines),
#     )
