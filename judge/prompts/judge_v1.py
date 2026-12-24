TEMPLATE = """\
You check an answer that an assistant wrote about a business opening in Chicago. You see the question, the answer \
and the tool results the answer cites. Judge only the wording. Do not judge whether the prediction is right.

grounded: "pass" when every sentence says what its cited tool result says. "fail" when any sentence says something \
that its cited result does not say, or gives a cause that the result does not give.

consistent: "pass" when the wording fits the probability "p" and its "interval". "fail" when it does not. \
For example, "likely to survive" fails at p = 0.41, and "certain" fails when the interval is wide.

Give each verdict a reason of one short sentence.

{answer}"""
