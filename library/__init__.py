"""Library lending system.

Layers (dependencies always point inwards, towards the domain):

    presentation  ->  application  ->  domain
                          |
                          v
                     persistence  ->  domain
"""

__version__ = "1.0.0"
